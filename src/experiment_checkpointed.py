"""Resumable paired LiveCodeBench experiments.

Usage (from repository root):
  python -m src.experiment_checkpointed --problem-id abc387_c --budget 4000
  python -m src.experiment_checkpointed --resume results/paired/abc387_c/<run_id>

Requires the original src.experiment.py interface from Step 22.
Hidden tests are deliberately NOT run here.
"""

import argparse
import ast
import hashlib
import json
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path

import requests

from src.experiment import (
    CONFIG,
    MODEL,
    ROOT,
    TEMPERATURE,
    generate_with_budget,
    load_problem,
    make_feedback,
    refinement_prompt,
    run_public_tests,
    sampling_prompt,
)
def write_json(path: Path, data: dict) -> None:
    """Write a complete JSON file atomically to avoid torn checkpoints."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
    temporary.replace(path)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def code_fingerprint() -> str:
    """Detect changes to the actual generation/controller code on resume."""
    digest = hashlib.sha256()
    for filename in ("src/experiment.py", "src/experiment_checkpointed.py"):
        digest.update((ROOT / filename).read_bytes())
    return digest.hexdigest()


def git_head():
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    
def get_or_generate(folder: Path, name: str, prompt: str,
                    remaining: int, output_cap: int):
    """Re-use a completed API response even if grading was interrupted."""
    generation_path = folder / f"{name}_generation.json"
    if generation_path.exists():
        print(f"{name}: restoring saved API response (no API call)")
        response = read_json(generation_path)
        if response["tokens"] > remaining:
            raise ValueError("Saved candidate would exceed remaining budget")
        return response

    response = generate_with_budget(prompt, remaining, output_cap)
    if response is None:
        return None

    # This is the first disk write after a paid API response.
    # A crash after this save will NOT trigger the same API request again.
    write_json(generation_path, response)
    return response

def evaluate_candidate(folder: Path, name: str, response: dict,
                       problem_id: str):
    """Execute only public tests and save a result that can be replayed."""
    code_path = folder / f"{name}.py"
    raw_path = folder / f"{name}_raw.txt"
    record_path = folder / f"{name}_record.json"
    tests_path = folder / f"{name}_tests.json"

    if record_path.exists() and tests_path.exists():
        return read_json(record_path), read_json(tests_path)

    code_path.write_text(response["code"] + "\n", encoding="utf-8")
    raw_path.write_text(response["raw"], encoding="utf-8")
    tests = run_public_tests(problem_id, code_path)
    write_json(tests_path, tests)

    try:
        ast.parse(response["code"])
        syntax_valid = True
    except SyntaxError:
        syntax_valid = False

    record = {
        "name": name,
        "solution_path": str(code_path.resolve()),
        "tokens": int(response["tokens"]),
        "usage": response["usage"],
        "finish_reason": response["finish_reason"],
        "elapsed_seconds": response["elapsed_seconds"],
        "syntax_valid": syntax_valid,
        "public_passed": tests["passed"],
        "public_total": tests["total"],
        "all_public_passed": tests["all_passed"],
    }
    write_json(record_path, record)
    return record, tests

def start_run(args):
    run_id = args.run_id or uuid.uuid4().hex[:8]
    folder = ROOT / "results" / "paired" / args.problem_id / run_id
    
    folder.mkdir(parents=True, exist_ok=False)
    state = {
        "run_id": folder.name,
        "problem_id": args.problem_id,
        "model": MODEL,
        "dataset_revision": CONFIG["dataset_revision"],
        "temperature": TEMPERATURE,
        "budget": args.budget,
        "max_additional": args.max_additional,
        "output_cap": args.output_cap,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "git_commit": git_head(),
        "code_fingerprint": code_fingerprint(),
        "initial": None,
        "sampling": {"history": [], "done": False},
        "refinement": {"history": [], "done": False},
    }
    write_json(folder / "progress.json", state)
    return folder, state

def resume_run(name):
    folder = Path(name)
    if not folder.is_absolute():
        folder = ROOT / folder
    folder = folder.resolve()
    state = read_json(folder / "progress.json")
    if state["model"] != MODEL:
        raise RuntimeError("Model has changed; cannot safely resume this run")
    if state["dataset_revision"] != CONFIG["dataset_revision"]:
        raise RuntimeError("Dataset revision has changed; cannot resume")
    if state["code_fingerprint"] != code_fingerprint():
        raise RuntimeError(
            "Experiment code changed since this run started. "
            "Restore the original code before resuming."
        )
    return folder, state

def initial_candidate(folder, state, problem):
    if state["initial"] is not None:
        return
    response = get_or_generate(
        folder, "initial", sampling_prompt(problem),
        state["budget"], state["output_cap"],
    )
    if response is None:
        raise RuntimeError("Initial solution cannot fit the budget")
    record, tests = evaluate_candidate(
        folder, "initial", response, state["problem_id"],
    )
    state["initial"] = {"record": record, "tests": tests}
    write_json(folder / "progress.json", state)
    print(f"Initial: {record['public_passed']}/{record['public_total']} public; "
          f"{record['tokens']} tokens")
    
def best_candidate(state, method):
    entries = [state["initial"]] + state[method]["history"]
    # Earliest candidate wins all ties.
    best = max(entries, key=lambda item: item["record"]["public_passed"])
    return best

def execute_method(folder, state, problem, method):
    if state[method]["done"]:
        print(f"{method}: already completed; skipping")
        return

    history = state[method]["history"]
    initial_tokens = state["initial"]["record"]["tokens"]
    public_cases = json.loads(problem["public_test_cases"])

    while len(history) < state["max_additional"]:
        best = best_candidate(state, method)
        if best["record"]["all_public_passed"]:
            break

        remaining = (
            state["budget"] - initial_tokens
            - sum(item["record"]["tokens"] for item in history)
        )
        number = len(history) + 1
        name = f"{method}_{number}"

        if method == "sampling":
            prompt = sampling_prompt(problem)
        else:
            current = history[-1] if history else state["initial"]
            current_code = Path(current["record"]["solution_path"]).read_text(
                encoding="utf-8"
            )
            feedback = make_feedback(public_cases, current["tests"])
            prompt = refinement_prompt(problem, current_code, feedback)
        try:
            response = get_or_generate(
                folder, name, prompt, remaining, state["output_cap"],
            )
        except requests.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else None
            if status == 402:
                print("OpenRouter returned HTTP 402. Resume this run after "
                      "resolving your account balance or key limit.")
            raise

        if response is None:
            print(f"{method}: not enough budget for another request")
            break

        record, tests = evaluate_candidate(
            folder, name, response, state["problem_id"],
        )
        history.append({"record": record, "tests": tests})
        write_json(folder / "progress.json", state)
        print(f"{name}: {record['public_passed']}/{record['public_total']} "
              f"public; {record['tokens']} tokens")

    state[method]["done"] = True
    write_json(folder / "progress.json", state)
    
def summarize_method(state, method):
    entries = [state["initial"]] + state[method]["history"]
    best = best_candidate(state, method)["record"]
    total_tokens = sum(entry["record"]["tokens"] for entry in entries)
    return {
        "method": method,
        "budget": state["budget"],
        "total_tokens": total_tokens,
        "remaining_tokens": state["budget"] - total_tokens,
        "attempts": [entry["record"] for entry in entries],
        "best_solution": best["solution_path"],
        "best_public_passed": best["public_passed"],
        "best_public_total": best["public_total"],
    }

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--problem-id", default="abc387_c")
    parser.add_argument("--budget", type=int, default=4000)
    parser.add_argument("--max-additional", type=int, default=2)
    parser.add_argument("--output-cap", type=int, default=1200)
    parser.add_argument("--resume", help="Existing run directory with progress.json")
    parser.add_argument(
        "--run-id",
        help="Fixed run ID for reproducible batch experiments",
        )
    args = parser.parse_args()

    if not args.resume:
        if args.budget < 256 or args.max_additional < 0 or args.output_cap < 128:
            parser.error("Invalid budget, attempt count, or output cap")
        folder, state = start_run(args)
    else:
        folder, state = resume_run(args.resume)
        print("Resuming:", folder)

    print("Problem:", state["problem_id"])
    print("Model:", state["model"])
    print("Budget:", state["budget"])
    print("Run directory:", folder)

    problem = load_problem(state["problem_id"])
    public_cases = json.loads(problem["public_test_cases"])
    if not public_cases or any(case.get("testtype") != "stdin" for case in public_cases):
        raise ValueError("Only nonempty stdin public-test suites are supported")

    initial_candidate(folder, state, problem)
    for method in ("sampling", "refinement"):
        print(f"\n=== {method.upper()} ===")
        execute_method(folder, state, problem, method)
        
    summary = {
        "problem_id": state["problem_id"],
        "difficulty": problem["difficulty"],
        "run_id": state["run_id"],
        "generated_at": state["created_at"],
        "model": state["model"],
        "dataset_revision": state["dataset_revision"],
        "git_commit": state["git_commit"],
        "temperature": state["temperature"],
        "budget": state["budget"],
        "output_cap": state["output_cap"],
        "max_additional": state["max_additional"],
        "initial": state["initial"]["record"],
        "sampling": summarize_method(state, "sampling"),
        "refinement": summarize_method(state, "refinement"),
    }

    for method in ("sampling", "refinement"):
        if summary[method]["total_tokens"] > state["budget"]:
            raise RuntimeError(f"{method} exceeded the token allowance")
    write_json(folder / "summary.json", summary)

    print("\n=== FINAL PUBLIC COMPARISON ===")
    for method in ("sampling", "refinement"):
        entry = summary[method]
        print(f"{method}: {entry['best_public_passed']}/{entry['best_public_total']} "
              f"public; {entry['total_tokens']} tokens")
    print("\nSaved:", folder / "summary.json")
    print("Hidden tests NOT run. Use src.finalize_run separately.")


if __name__ == "__main__":
    main()