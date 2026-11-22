import argparse
import json
import subprocess
import uuid
from pathlib import Path

from huggingface_hub import hf_hub_download
from src.output_checker import outputs_match
from src.hidden_cases import load_hidden_cases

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

parser.add_argument(
    "--suite",
    choices=["public", "hidden"],
    default="public",
    help="Which benchmark tests to evaluate"
)

parser.add_argument(
    "--limit",
    type=int,
    default=None,
    help="Optional number of tests for a smoke check"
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

if args.suite == "public":
    cases = json.loads(problem["public_test_cases"])
else:
    cases = load_hidden_cases(
        problem["private_test_cases"]
    )

total_available = len(cases)

if args.limit is not None:
    if args.limit < 1:
        parser.error("--limit must be positive")
    cases = cases[:args.limit]

print("Problem:", PROBLEM_ID)
print("Test suite:", args.suite)
print("Tests to run:", len(cases))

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
        "python", "-B", "-c", #This runs the generated program with an internal timer after Python has started inside Docker.
        (
            "import runpy, signal, sys\n"
            "sys.path.insert(0, '/work')\n"
            "class LimitExceeded(Exception): pass\n"
            "def abort(signum, frame): raise LimitExceeded()\n"
            "signal.signal(signal.SIGALRM, abort)\n"
            "signal.setitimer(signal.ITIMER_REAL, 6)\n"
            "try:\n"
            "    runpy.run_path('/work/solution.py', run_name='__main__')\n"
            "except LimitExceeded:\n"
            "    sys.stderr.write('CAPSTONE_TIME_LIMIT_EXCEEDED\\n')\n"
            "    sys.exit(124)\n"
        ),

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

    if (
            result.returncode == 124
            and "CAPSTONE_TIME_LIMIT_EXCEEDED" in result.stderr
        ):
            status = "timeout"
    elif result.returncode != 0:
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

from collections import Counter

results = []

for index, case in enumerate(cases, start=1):
    if args.suite == "public":
        print(f"\nRunning public test {index}...")
    else:
        print(
            f"Running hidden test {index}/{len(cases)}",
            end="\r",
            flush=True,
        )

    outcome = run_test(case)
    results.append(outcome)

    # Public feedback may be inspected by the model.
    # Hidden feedback must remain restricted.
    if args.suite == "public":
        print("Status:", outcome["status"])
        if outcome["stderr"]:
            print("Error:", outcome["stderr"][:500])

passed = sum(
    result["status"] == "passed"
    for result in results
)

complete = len(cases) == total_available

summary = {
    "problem_id": PROBLEM_ID,
    "suite": args.suite,
    "passed": passed,
    "total": len(results),
    "complete": complete,
    "all_passed": (
        passed == len(results)
        if complete else None
    ),
}

if args.suite == "public":
    summary["tests"] = results
    filename = "public_test_results.json"
else:
    # Do not save hidden inputs, expected outputs,
    # actual outputs, or error messages.
    summary["status_counts"] = dict(
        Counter(r["status"] for r in results)
    )
    filename = "hidden_test_results.json"

output_dir = ROOT / "results" / PROBLEM_ID
output_dir.mkdir(parents=True, exist_ok=True)

(output_dir / filename).write_text(
    json.dumps(summary, indent=2),
    encoding="utf-8",
)

print("\n--- Final Summary ---")
print(f"Tests passed: {passed}/{len(results)}")
print("Complete evaluation:", complete)
print("Saved:", filename)
