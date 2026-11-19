#This script uses your existing Docker tester rather than introducing another evaluation system.

#It records token usage and attempts, but it does not yet enforce a shared token budget. That functionality must be added before the final comparison

import argparse
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

import requests
from dotenv import load_dotenv
from huggingface_hub import hf_hub_download
from src.code_extraction import extract_python_code

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

CONFIG = json.loads(
    (ROOT / "config/experiment.json").read_text()
)

MODEL = CONFIG["model"]
API_KEY = os.getenv("OPENROUTER_API_KEY")

if not API_KEY:
    raise RuntimeError("OPENROUTER_API_KEY is missing")


def load_problem(problem_id):
    path = hf_hub_download(
        repo_id=CONFIG["dataset"],
        filename="test6.jsonl",
        repo_type="dataset",
        revision=CONFIG["dataset_revision"],
    )

    with open(path, encoding="utf-8") as f:
        for line in f:
            problem = json.loads(line)
            if problem["question_id"] == problem_id:
                return problem

    raise ValueError(f"Problem not found: {problem_id}")


def generate_solution(problem):
    prompt = (
        "Solve the following programming problem in Python 3.\n"
        "Read input from standard input.\n"
        "Write output to standard output.\n"
        "Return only executable Python code.\n\n"
        + problem["question_content"]
    )

    response = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": MODEL,
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.7,
            "max_completion_tokens": 2048,
        },
        timeout=120,
    )

    response.raise_for_status()
    data = response.json()

    content = data["choices"][0]["message"]["content"]

    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("Model returned no code")

    code = extract_python_code(content)
    lines = code.splitlines()

    if (
        len(lines) >= 3
        and lines[0].startswith("```")
        and lines[-1].strip() == "```"
    ):
        code = "\n".join(lines[1:-1])

    return code, data.get("usage") or {}


def run_public_tests(problem_id, solution_path):
    # The existing evaluator saves its output here.
    result_path = (
        ROOT / "results" / problem_id
        / "public_test_results.json"
    )

    # Avoid accidentally reading results from an earlier run.
    result_path.unlink(missing_ok=True)

    command = [
        sys.executable,
        "-m",
        "src.test_public",
        "--suite", "public",
        "--problem-id", problem_id,
        "--solution", str(solution_path),
    ]

    process = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=300,
    )

    if process.returncode != 0:
        raise RuntimeError(
            "Public evaluator failed:\n"
            + process.stdout + process.stderr
        )

    if not result_path.exists():
        raise RuntimeError("Evaluator did not save results")

    return json.loads(result_path.read_text())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--problem-id", default="abc387_c")
    parser.add_argument("--attempts", type=int, default=3)
    args = parser.parse_args()

    if args.attempts < 1:
        parser.error("--attempts must be positive")

    problem = load_problem(args.problem_id)

    run_id = uuid.uuid4().hex[:8]
    output_dir = (
        ROOT / "results" / "sampling"
        / args.problem_id / run_id
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    print("Problem:", problem["question_title"])
    print("Difficulty:", problem["difficulty"])
    print("Model:", MODEL)

    attempts = []
    total_tokens = 0

    for number in range(1, args.attempts + 1):
        print(f"\n--- Independent Attempt {number} ---")

        code, usage = generate_solution(problem)

        solution_path = output_dir / f"attempt_{number}.py"
        solution_path.write_text(code + "\n")

        test_result = run_public_tests(
            args.problem_id, solution_path
        )

        tokens = usage.get("total_tokens") or (
            (usage.get("prompt_tokens") or 0)
            + (usage.get("completion_tokens") or 0)
        )
        total_tokens += tokens

        attempt = {
            "number": number,
            "solution_file": str(solution_path),
            "public_passed": test_result["passed"],
            "public_total": test_result["total"],
            "all_public_passed": test_result["all_passed"],
            "usage": usage,
        }
        attempts.append(attempt)

        print(
            f"Public tests: "
            f"{attempt['public_passed']}/"
            f"{attempt['public_total']}"
        )
        print("Tokens:", tokens)

        # Preserve the complete public result for analysis.
        (output_dir / f"attempt_{number}_tests.json").write_text(
            json.dumps(test_result, indent=2)
        )

    # Highest public-test score wins.
    # On ties, max() returns the earliest candidate.
    best = max(
        attempts,
        key=lambda a: a["public_passed"]
    )

    summary = {
        "problem_id": args.problem_id,
        "run_id": run_id,
        "model": MODEL,
        "method": "independent_sampling",
        "total_tokens": total_tokens,
        "attempts": attempts,
        "best_attempt": best["number"],
    }

    (output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2)
    )

    print("\n=== SAMPLING RESULTS ===")
    print("Total attempts:", len(attempts))
    print("Total tokens:", total_tokens)
    print("Best attempt:", best["number"])
    print(
        "Best public score:",
        f"{best['public_passed']}/{best['public_total']}"
    )
    print("Saved to:", output_dir)


if __name__ == "__main__":
    main()
