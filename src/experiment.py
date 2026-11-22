
#What this implementation guarantees
#Both methods receive the same initial solution. 
# Sampling gets fresh prompts; refinement receives the latest code and its public-test feedback. 
# Both count all model input and output tokens and stop when another request cannot fit within the estimated remaining allowance.

#The selected candidate is the one passing the most public tests, with the earliest candidate breaking ties.

#One limitation is important: pre-call token counting is an estimate, not an exact provider-side guarantee.
# The script checks the actual usage after every call and rejects runs that exceed the allowance. 
# For final experiments, we should also record the provider and verify that these budget checks behave consistently.

import argparse
import ast
import json
import os
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import requests
import tiktoken
from dotenv import load_dotenv

from src.independent_sampling import (
    ROOT,
    load_problem,
    run_public_tests,
)
from src.test_guided_refinement import make_feedback
from src.code_extraction import extract_python_code


load_dotenv(ROOT / ".env")

CONFIG = json.loads(
    (ROOT / "config/experiment.json").read_text()
)

MODEL = CONFIG["model"]
API_KEY = os.getenv("OPENROUTER_API_KEY")

TEMPERATURE = 0.7
ENCODING = tiktoken.encoding_for_model("gpt-4o")

if not API_KEY:
    raise RuntimeError("Missing OPENROUTER_API_KEY")


def sampling_prompt(problem):
    return (
        "Solve the following programming problem in Python 3.\n"
        "Read input from standard input.\n"
        "Write output to standard output.\n"
        "Return only executable Python code.\n\n"
        + problem["question_content"]
    )


def refinement_prompt(problem, code, feedback):
    return (
        "Solve the following programming problem in Python 3.\n"
        "Read input from standard input.\n"
        "Write output to standard output.\n\n"
        "Problem:\n"
        + problem["question_content"]
        + "\n\nCurrent incorrect solution:\n"
        + code
        + "\n\nPublic test feedback:\n"
        + feedback
        + "\n\nRepair the existing solution. "
        "Return the complete corrected Python code only."
    )


def generate_with_budget(prompt, remaining, output_cap):
    # Reserve extra tokens for chat-message formatting
    # and potential tokenizer differences.
    estimated_input = len(ENCODING.encode(prompt)) + 128

    allowed_output = min(
        output_cap,
        remaining - estimated_input,
    )

    if allowed_output < 128:
        return None

    start = time.perf_counter()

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
            "temperature": TEMPERATURE,
            "max_completion_tokens": allowed_output,
        },
        timeout=180,
    )

    elapsed = time.perf_counter() - start

    
    if response.status_code == 402:
        try:
            error = response.json().get("error", {})
        except ValueError:
            error = {}

        metadata = error.get("metadata") or {}

        print("\n=== OPENROUTER PAYMENT ERROR ===")
        print("Message:", error.get("message", "Payment required"))
        print("Limit source:", metadata.get("limit_source", "unknown"))
        print("Remedy:", metadata.get("remedy_hint", "Check OpenRouter credits"))

        raise RuntimeError(
            "OpenRouter rejected the request. "
            "Experiment incomplete; no further API calls made."
        )

    response.raise_for_status()
    data = response.json()


    choice = data["choices"][0]
    raw = choice["message"]["content"]

    if not isinstance(raw, str) or not raw.strip():
        raise RuntimeError("Model returned empty content")

    usage = data.get("usage") or {}
    tokens = usage.get("total_tokens")

    if tokens is None:
        raise RuntimeError(
            "Missing API token usage; cannot verify budget"
        )

    tokens = int(tokens)

    if tokens > remaining:
        raise RuntimeError(
            "API usage exceeded remaining budget. "
            "Mark this run invalid and increase "
            "the safety margin."
        )

    return {
        "code": extract_python_code(raw),
        "raw": raw,
        "tokens": tokens,
        "usage": usage,
        "finish_reason": choice.get("finish_reason"),
        "elapsed_seconds": elapsed,
    }


def save_candidate(folder, name, response, problem_id):
    folder.mkdir(parents=True, exist_ok=True)

    code_path = folder / f"{name}.py"
    code_path.write_text(
        response["code"] + "\n",
        encoding="utf-8",
    )

    (folder / f"{name}_raw.txt").write_text(
        response["raw"],
        encoding="utf-8",
    )

    tests = run_public_tests(problem_id, code_path)

    (folder / f"{name}_tests.json").write_text(
        json.dumps(tests, indent=2),
        encoding="utf-8",
    )

    try:
        ast.parse(response["code"])
        syntax_valid = True
    except SyntaxError:
        syntax_valid = False

    record = {
        "name": name,
        "solution_path": str(code_path),
        "tokens": response["tokens"],
        "usage": response["usage"],
        "finish_reason": response["finish_reason"],
        "elapsed_seconds": response["elapsed_seconds"],
        "syntax_valid": syntax_valid,
        "public_passed": tests["passed"],
        "public_total": tests["total"],
        "all_public_passed": tests["all_passed"],
    }

    return record, tests


def run_strategy(
    method,
    problem,
    initial_record,
    initial_tests,
    budget,
    output_cap,
    max_additional,
    folder,
):
    attempts = [initial_record.copy()]
    total_tokens = initial_record["tokens"]

    best = initial_record
    current_code = Path(
        initial_record["solution_path"]
    ).read_text(encoding="utf-8")
    current_tests = initial_tests

    for number in range(1, max_additional + 1):
        if current_tests["all_passed"] and method == "refinement":
            break

        if best["all_public_passed"] and method == "sampling":
            break

        remaining = budget - total_tokens

        if method == "sampling":
            prompt = sampling_prompt(problem)
        else:
            feedback = make_feedback(
                json.loads(problem["public_test_cases"]),
                current_tests,
            )
            prompt = refinement_prompt(
                problem, current_code, feedback
            )

        response = generate_with_budget(
            prompt,
            remaining,
            output_cap,
        )

        if response is None:
            print(
                f"{method}: insufficient remaining budget"
            )
            break

        name = f"{method}_{number}"

        record, tests = save_candidate(
            folder,
            name,
            response,
            problem["question_id"],
        )

        total_tokens += record["tokens"]
        attempts.append(record)

        if record["public_passed"] > best["public_passed"]:
            best = record

        if method == "refinement":
            current_code = response["code"]
            current_tests = tests

        print(
            f"{method} attempt {number}: "
            f"{record['public_passed']}/"
            f"{record['public_total']} public tests, "
            f"{record['tokens']} tokens"
        )

    result = {
        "method": method,
        "budget": budget,
        "total_tokens": total_tokens,
        "remaining_tokens": budget - total_tokens,
        "attempts": attempts,
        "best_solution": best["solution_path"],
        "best_public_passed": best["public_passed"],
        "best_public_total": best["public_total"],
    }

    return result


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--problem-id",
        default="abc387_c",
    )
    parser.add_argument(
        "--budget",
        type=int,
        default=4000,
    )
    parser.add_argument(
        "--max-additional",
        type=int,
        default=2,
    )
    parser.add_argument(
        "--output-cap",
        type=int,
        default=1200,
    )

    args = parser.parse_args()

    if args.budget < 256:
        parser.error("--budget must be at least 256")

    if args.max_additional < 0:
        parser.error("--max-additional must be nonnegative")

    if args.output_cap < 128:
        parser.error("--output-cap must be at least 128")

    problem = load_problem(args.problem_id)

    public_cases = json.loads(problem["public_test_cases"])
    if any(c.get("testtype") != "stdin" for c in public_cases):
        raise ValueError("Only stdin tests are supported")

    run_id = uuid.uuid4().hex[:8]

    folder = (
        ROOT / "results" / "paired"
        / args.problem_id / run_id
    )
    folder.mkdir(parents=True, exist_ok=True)

    print("Problem:", args.problem_id)
    print("Model:", MODEL)
    print("Budget per strategy:", args.budget)

    # Generate one shared starting solution.
    print("\n=== SHARED INITIAL GENERATION ===")

    initial_response = generate_with_budget(
        sampling_prompt(problem),
        args.budget,
        args.output_cap,
    )

    if initial_response is None:
        raise RuntimeError("Initial generation cannot fit budget")

    initial_record, initial_tests = save_candidate(
        folder,
        "initial",
        initial_response,
        args.problem_id,
    )

    print(
        "Initial public score:",
        f"{initial_record['public_passed']}/"
        f"{initial_record['public_total']}"
    )
    print("Initial tokens:", initial_record["tokens"])

    # Both strategies receive the exact same initial code.
    print("\n=== INDEPENDENT SAMPLING ===")

    sampling = run_strategy(
        "sampling",
        problem,
        initial_record,
        initial_tests,
        args.budget,
        args.output_cap,
        args.max_additional,
        folder,
    )

    print("\n=== TEST-GUIDED REFINEMENT ===")

    refinement = run_strategy(
        "refinement",
        problem,
        initial_record,
        initial_tests,
        args.budget,
        args.output_cap,
        args.max_additional,
        folder,
    )

    try:
        git_commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            text=True,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        git_commit = None

    summary = {
        "problem_id": args.problem_id,
        "difficulty": problem["difficulty"],
        "run_id": run_id,
        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "model": MODEL,
        "dataset_revision": CONFIG["dataset_revision"],
        "git_commit": git_commit,
        "temperature": TEMPERATURE,
        "budget": args.budget,
        "output_cap": args.output_cap,
        "max_additional": args.max_additional,
        "initial": initial_record,
        "sampling": sampling,
        "refinement": refinement,
    }

    (folder / "summary.json").write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )

    print("\n=== FINAL PUBLIC COMPARISON ===")

    for method in ["sampling", "refinement"]:
        result = summary[method]

        print(
            f"{method}: "
            f"{result['best_public_passed']}/"
            f"{result['best_public_total']} public tests, "
            f"{result['total_tokens']} tokens"
        )

    print("\nResults saved to:", folder)
    print("Hidden tests have NOT been run.")


if __name__ == "__main__":
    main()
