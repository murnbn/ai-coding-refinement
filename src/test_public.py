import argparse
import json
import subprocess
import uuid
from pathlib import Path

from huggingface_hub import hf_hub_download
from src.output_checker import outputs_match

ROOT = Path(__file__).resolve().parents[1]

config = json.loads(
    (ROOT / "config/experiment.json").read_text()
)


parser = argparse.ArgumentParser(
    description="Run LiveCodeBench public tests in Docker"
)

parser.add_argument(
    "--problem-id",
    default="abc387_c",
    help="LiveCodeBench problem ID"
)

parser.add_argument(
    "--solution",
    default=None,
    help="Path to a Python solution file"
)

args = parser.parse_args()

PROBLEM_ID = args.problem_id

SOLUTION = (
    Path(args.solution).resolve()
    if args.solution
    else ROOT / "results" / PROBLEM_ID / "solution.py"
)
IMAGE = "python:3.11-slim"

# 1. Load the benchmark data.
dataset_file = hf_hub_download(
    repo_id=config["dataset"],
    filename="test6.jsonl",
    repo_type="dataset",
    revision=config["dataset_revision"],
)

problem = None

with open(dataset_file, encoding="utf-8") as f:
    for line in f:
        item = json.loads(line)
        if item["question_id"] == PROBLEM_ID:
            problem = item
            break

if problem is None:
    raise ValueError("Problem not found")

if not SOLUTION.is_file():
    raise FileNotFoundError(SOLUTION)

# 2. Load ONLY public tests.
cases = json.loads(problem["public_test_cases"])

print("Problem:", PROBLEM_ID)
print("Public tests:", len(cases))


def run_test(case):
    if case.get("testtype") != "stdin":
        raise ValueError(
            "This runner currently supports stdin tests only."
        )

    container_name = "capstone-" + uuid.uuid4().hex[:12]

    # Restrict generated code to a Docker container.
    command = [
        "docker", "run",
        "--rm",
        "-i",
        "--name", container_name,
        "--network", "none",
        "--read-only",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "--memory", "256m",
        "--memory-swap", "256m",
        "--cpus", "1",
        "--pids-limit", "64",
        "--user", "65534:65534",
        "--tmpfs", "/tmp:rw,nosuid,size=16m",
        "--mount",
        f"type=bind,src={SOLUTION.resolve()},"
        "dst=/work/solution.py,readonly",
        IMAGE,
        "python", "-B", "/work/solution.py",
    ]

    try:
        result = subprocess.run(
            command,
            input=case["input"],
            text=True,
            capture_output=True,
            timeout=15,
        )

    except subprocess.TimeoutExpired:
        # Force-remove a container if the Docker command
        # exceeds the wall-clock timeout.
        subprocess.run(
            ["docker", "rm", "-f", container_name],
            capture_output=True,
            timeout=10,
        )
        return {
            "status": "timeout",
            "actual": "",
            "stderr": "Execution timed out",
        }

    expected = case["output"].strip()
    actual = result.stdout.strip()

    if result.returncode != 0:
        status = "runtime_error"
    elif outputs_match(actual, expected):
        status = "passed"
    else:
        status = "wrong_answer"

    return {
        "status": status,
        "expected": expected,
        "actual": actual[:2000],
        "stderr": result.stderr[:2000],
        "exit_code": result.returncode,
    }


# 3. Run every public test.
results = []

for index, case in enumerate(cases, start=1):
    print(f"\nRunning public test {index}...")

    outcome = run_test(case)
    results.append(outcome)

    print("Status:", outcome["status"])

    if outcome["stderr"]:
        print("Error:", outcome["stderr"][:500])


# 4. Save results.
passed = sum(r["status"] == "passed" for r in results)

summary = {
    "problem_id": PROBLEM_ID,
    "passed": passed,
    "total": len(results),
    "all_passed": passed == len(results),
    "tests": results,
}

output = ROOT / "results" / PROBLEM_ID
output.mkdir(parents=True, exist_ok=True)

(output / "public_test_results.json").write_text(
    json.dumps(summary, indent=2),
    encoding="utf-8",
)

print("\n--- Final Summary ---")
print(f"Public tests passed: {passed}/{len(results)}")
print("Saved: public_test_results.json")
