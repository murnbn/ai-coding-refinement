
import re
import argparse
import json
import os
import shutil
import uuid
from pathlib import Path

import requests
from dotenv import load_dotenv

from src.independent_sampling import (
    ROOT,
    load_problem,
    run_public_tests,
)
from src.code_extraction import extract_python_code

load_dotenv(ROOT / ".env")

API_KEY = os.getenv("OPENROUTER_API_KEY")
CONFIG = json.loads(
    (ROOT / "config/experiment.json").read_text()
)

MODEL = CONFIG["model"]

if not API_KEY:
    raise RuntimeError("Missing OPENROUTER_API_KEY")


def token_count(usage):
    total = usage.get("total_tokens")
    if total is not None:
        return total

    prompt = usage.get("prompt_tokens")
    completion = usage.get("completion_tokens")

    if prompt is None or completion is None:
        raise ValueError("Missing token usage information")

    return prompt + completion


def make_feedback(public_cases, test_result):
    failures = []

    for case, outcome in zip(
        public_cases, test_result["tests"]
    ):
        if outcome["status"] == "passed":
            continue

        failures.append({
            "status": outcome["status"],
            "input": case["input"][:1500],
            "expected": case["output"][:1500],
            "actual": outcome.get("actual", "")[:1500],
            "error": outcome.get("stderr", "")[:1500],
        })

    return json.dumps(
        failures[:3],
        indent=2,
        ensure_ascii=False,
    )


def repair_solution(problem, previous_code, feedback):
    prompt = (
        "Solve the following programming problem in Python 3.\n"
        "Read input from standard input.\n"
        "Write output to standard output.\n\n"
        "Problem:\n"
        + problem["question_content"]
        + "\n\nCurrent incorrect solution:\n"
        + previous_code
        + "\n\nPublic test feedback:\n"
        + feedback
        + "\n\nRepair the existing solution. "
        "Return the complete corrected Python code only."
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

    choice = data["choices"][0]
    code = choice["message"]["content"]

    if not isinstance(code, str) or not code.strip():
        raise RuntimeError("Model returned empty code")

        
    # Preserve the original model response.
    raw_content = code
    code = extract_python_code(raw_content)

    # Extract a Python fenced code block even when the
    # model includes explanations before or after it.
    match = re.search(
        r"```(?:python|py)?[ \t]*\r?\n(.*?)\r?\n```",
        raw_content,
        flags=re.DOTALL | re.IGNORECASE,
    )

    if match:
        code = match.group(1).strip()
    else:
        code = raw_content.strip()

    return (
        code,
        data.get("usage") or {},
        choice.get("finish_reason"),
        raw_content,
    )


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--problem-id",
        default="abc387_c",
    )
    parser.add_argument(
        "--sampling-run",
        required=True,
        help="Path to an existing sampling run folder",
    )
    parser.add_argument(
        "--repairs",
        type=int,
        default=2,
    )

    args = parser.parse_args()

    if args.repairs < 0:
        parser.error("--repairs must be nonnegative")

    sampling_dir = Path(args.sampling_run).resolve()
    sampling_summary = json.loads(
        (sampling_dir / "summary.json").read_text()
    )

    if sampling_summary["problem_id"] != args.problem_id:
        raise ValueError("Problem IDs do not match")

    if sampling_summary["model"] != MODEL:
        raise ValueError("Sampling model does not match configuration")

    problem = load_problem(args.problem_id)
    public_cases = json.loads(problem["public_test_cases"])

    run_id = uuid.uuid4().hex[:8]
    output_dir = (
        ROOT / "results" / "refinement"
        / args.problem_id / run_id
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    # Reuse the exact first sampling candidate.
    initial_source = sampling_dir / "attempt_1.py"
    initial_path = output_dir / "initial.py"
    shutil.copyfile(initial_source, initial_path)

    initial_usage = sampling_summary["attempts"][0]["usage"]
    initial_tests = json.loads(
        (sampling_dir / "attempt_1_tests.json").read_text()
    )

    total_tokens = token_count(initial_usage)

    attempts = [{
        "number": 0,
        "type": "initial",
        "solution_file": str(initial_path),
        "public_passed": initial_tests["passed"],
        "public_total": initial_tests["total"],
        "all_public_passed": initial_tests["all_passed"],
        "tokens": token_count(initial_usage),
    }]

    current_code = initial_path.read_text()
    current_tests = initial_tests

    print("Problem:", problem["question_title"])
    print("Model:", MODEL)
    print("Initial public score:",
          f"{initial_tests['passed']}/{initial_tests['total']}")
    print("Initial tokens:", total_tokens)

    for number in range(1, args.repairs + 1):
        if current_tests["all_passed"]:
            print("All public tests passed. Stopping.")
            break

        print(f"\n--- Repair {number} ---")

        feedback = make_feedback(
            public_cases,
            current_tests,
        )

        code, usage, finish_reason, raw_content = repair_solution(
            problem,
            current_code,
            feedback,
        )
        (output_dir / f"repair_{number}_raw.txt").write_text(
            raw_content,
            encoding="utf-8",
            )

        solution_path = output_dir / f"repair_{number}.py"
        solution_path.write_text(code + "\n")

        test_result = run_public_tests(
            args.problem_id,
            solution_path,
        )

        tokens = token_count(usage)
        total_tokens += tokens

        attempts.append({
            "number": number,
            "type": "repair",
            "solution_file": str(solution_path),
            "public_passed": test_result["passed"],
            "public_total": test_result["total"],
            "all_public_passed": test_result["all_passed"],
            "tokens": tokens,
            "finish_reason": finish_reason,
        })

        (output_dir / f"repair_{number}_tests.json").write_text(
            json.dumps(test_result, indent=2)
        )

        current_code = code
        current_tests = test_result

        print(
            "Public tests:",
            f"{test_result['passed']}/{test_result['total']}",
        )
        print("Tokens:", tokens)

    best = max(
        attempts,
        key=lambda item: item["public_passed"],
    )

    summary = {
        "problem_id": args.problem_id,
        "method": "test_guided_refinement",
        "model": MODEL,
        "source_sampling_run": str(sampling_dir),
        "total_tokens": total_tokens,
        "attempts": attempts,
        "best_attempt": best["number"],
        "best_solution": best["solution_file"],
        "best_public_passed": best["public_passed"],
    }

    (output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2)
    )

    print("\n=== REFINEMENT RESULTS ===")
    print("Repairs made:", len(attempts) - 1)
    print("Total tokens:", total_tokens)
    print("Best candidate:", best["type"], best["number"])
    print(
        "Best public score:",
        f"{best['public_passed']}/{best['public_total']}"
    )
    print("Saved to:", output_dir)


if __name__ == "__main__":
    main()
