"""Run frozen paired LiveCodeBench experiments in reproducible, resumable batches.

Requires src.experiment_checkpointed to support --run-id, and an existing
src.finalize_run module. Run from the repository root using -m.

Examples:
    python -m src.run_main_batch --dry-run
    python -m src.run_main_batch --max-trials 1
    python -m src.run_main_batch --max-trials 5
    python -m src.run_main_batch --only-problem abc400_a --max-trials 2
"""

import argparse
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SELECTION = ROOT / "data" / "main_selection.json"
CONFIG = ROOT / "config" / "experiment.json"
EXPECTED_MODEL = "openai/gpt-4.1-2025-04-14"
EXPECTED_REVISION = "0fe84c3912ea0c4d4a78037083943e8f0c4dd505"
COUNTS = {"easy": 8, "medium": 12, "hard": 10}
BUDGET = 4000
MAX_ADDITIONAL = 2
OUTPUT_CAP = 1200
TRIALS_PER_PROBLEM = 3

# These were used for debugging or model calibration and must never enter
# the main evaluation. Pilot problems are excluded automatically below.
DEVELOPMENT_IDS = {
    "abc387_b", "abc387_c", "abc397_a", "abc390_d", "abc388_d",
    "arc193_d", "abc393_d", "abc390_b", "abc398_a", "abc393_b",
    "abc392_b", "abc395_b", "abc400_d", "abc395_c", "abc399_d",
}
def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check_selection():
    config = load_json(CONFIG)
    selection = load_json(SELECTION)
    pilot = load_json(ROOT / "data" / "pilot_selection.json")
    problems = selection["problems"]

    if config["model"] != EXPECTED_MODEL:
        raise RuntimeError(f"Model changed: {config['model']}")
    if config["dataset_revision"] != EXPECTED_REVISION:
        raise RuntimeError("Experiment dataset revision differs from frozen revision")
    if selection["dataset_revision"] != EXPECTED_REVISION:
        raise RuntimeError("Selection revision differs from frozen revision")

    ids = [p["problem_id"] for p in problems]
    if len(ids) != 30 or len(set(ids)) != 30:
        raise RuntimeError("Expected 30 unique main problem IDs")
    if Counter(p["difficulty"].lower() for p in problems) != COUNTS:
        raise RuntimeError("Main difficulty distribution has changed")

    pilot_ids = {p["problem_id"] for p in pilot["problems"]}
    excluded = set(selection.get("excluded_problem_ids", []))
    prohibited = pilot_ids | DEVELOPMENT_IDS
    if set(ids) & prohibited:
        raise RuntimeError("Main dataset overlaps development/pilot problems")
    if not prohibited <= excluded:
        missing = sorted(prohibited - excluded)
        raise RuntimeError(f"Selection's exclusion record is incomplete: {missing}")
    if set(ids) & excluded:
        raise RuntimeError("Main dataset includes a listed excluded problem")
    return problems

def clean_git_tree():
    # The selected main dataset must be part of the committed protocol.
    subprocess.run(
        ["git", "ls-files", "--error-unmatch", "data/main_selection.json"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    result = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    if result.stdout.strip():
        raise RuntimeError(
            "Working tree has uncommitted changes; commit the frozen "
            "experimental code/configuration before paid main runs:\n"
            + result.stdout
        )


def command(argv):
    print("$", " ".join(argv), flush=True)
    subprocess.run(argv, cwd=ROOT, check=True)


def state_for(folder):
    if (folder / "final_evaluation.json").is_file():
        return "complete"
    if (folder / "summary.json").is_file():
        return "finalize"
    if (folder / "progress.json").is_file():
        return "resume"
    if folder.exists():
        return "blocked"  # Do not overwrite ambiguous partial directories.
    return "new"

def run_one(problem_id, trial):
    run_id = f"main-t{trial:02d}"
    folder = ROOT / "results" / "paired" / problem_id / run_id
    state = state_for(folder)
    print(f"\n=== {problem_id} / trial {trial} / {state} ===", flush=True)

    if state == "blocked":
        raise RuntimeError(
            f"{folder} exists without a checkpoint; inspect it manually"
        )
    if state == "complete":
        return
    if state == "new":
        command([
            sys.executable, "-m", "src.experiment_checkpointed",
            "--problem-id", problem_id,
            "--run-id", run_id,
            "--budget", str(BUDGET),
            "--max-additional", str(MAX_ADDITIONAL),
            "--output-cap", str(OUTPUT_CAP),
        ])
    elif state == "resume":
        command([
            sys.executable, "-m", "src.experiment_checkpointed",
            "--resume", str(folder),
        ])
    summary_path = folder / "summary.json"
    if not summary_path.is_file():
        raise RuntimeError(f"Missing summary after experiment: {summary_path}")
    summary = load_json(summary_path)
    if summary["problem_id"] != problem_id or summary["model"] != EXPECTED_MODEL:
        raise RuntimeError("Summary identity/model verification failed")
    if summary["budget"] != BUDGET or summary["output_cap"] != OUTPUT_CAP:
        raise RuntimeError("Summary differs from frozen budget or output cap")
    if summary["max_additional"] != MAX_ADDITIONAL:
        raise RuntimeError("Summary attempt cap differs from frozen value")
    if any(summary[m]["total_tokens"] > BUDGET for m in ("sampling", "refinement")):
        raise RuntimeError("Token budget exceeded")

    command([
        sys.executable, "-m", "src.finalize_run",
        "--run-dir", str(folder),
    ])
    if not (folder / "final_evaluation.json").is_file():
        raise RuntimeError(f"Final evaluation missing: {folder}")
    
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="List trial states without spending credits")
    parser.add_argument("--max-trials", type=int, default=1,
                        help="Maximum pending trial slots to process (default 1)")
    parser.add_argument("--only-problem", help="Restrict to one selected main problem ID")
    args = parser.parse_args()
    if args.max_trials < 1:
        parser.error("--max-trials must be >= 1")

    problems = check_selection()
    if args.only_problem:
        problems = [p for p in problems if p["problem_id"] == args.only_problem]
        if not problems:
            parser.error("--only-problem is not in frozen main selection")

    slots = [(p["problem_id"], trial)
             for p in problems for trial in range(1, TRIALS_PER_PROBLEM + 1)]
    counts = Counter(state_for(ROOT / "results" / "paired" / pid / f"main-t{trial:02d}")
                     for pid, trial in slots)
    print("Frozen main experiment:", len(slots), "trial slots")
    print("Status:", dict(counts), flush=True)

    if args.dry_run:
        for pid, trial in slots:
            folder = ROOT / "results" / "paired" / pid / f"main-t{trial:02d}"
            print(f"{pid} trial {trial}: {state_for(folder)}")
        return
    
    clean_git_tree()
    # All formal trials must use one immutable Git revision. Save the SHA
    # locally before the first paid request and reject later code changes.
    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    anchor = ROOT / "results" / "main_batch_git_commit.txt"
    anchor.parent.mkdir(parents=True, exist_ok=True)
    if anchor.exists():
        if anchor.read_text(encoding="utf-8").strip() != revision:
            raise RuntimeError(
                "Git commit differs from the frozen main-run commit. "
                "Do not silently mix experiment versions."
            )
    else:
        with anchor.open("x", encoding="utf-8") as stream:
            stream.write(revision + "\n")
        print("Frozen main Git commit:", revision)

    processed = 0
    for pid, trial in slots:
        folder = ROOT / "results" / "paired" / pid / f"main-t{trial:02d}"
        if state_for(folder) == "complete":
            continue
        run_one(pid, trial)
        processed += 1
        if processed >= args.max_trials:
            break

    print(f"\nProcessed {processed} pending trials in this invocation.")
    if processed == 0:
        print("No pending trials found in the selected scope.")


if __name__ == "__main__":
    main()
