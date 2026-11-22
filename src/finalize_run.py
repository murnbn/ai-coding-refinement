
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(data, indent=2),
        encoding="utf-8",
    )
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", required=True)
    args = parser.parse_args()

    run_dir = Path(args.run_dir)
    if not run_dir.is_absolute():
        run_dir = ROOT / run_dir
    run_dir = run_dir.resolve()

    summary = read_json(run_dir / "summary.json")
    problem_id = summary["problem_id"]

    final_path = run_dir / "final_evaluation.json"

    final = {
        "problem_id": problem_id,
        "run_id": summary["run_id"],
        "model": summary["model"],
        "budget": summary["budget"],
        "strategies": {},
    }

    for method in ("sampling", "refinement"):
        print(f"\n=== {method.upper()} ===")

        info = summary[method]
        solution = Path(info["best_solution"])

        if not solution.is_absolute():
            solution = ROOT / solution

        solution = solution.resolve()

        if not solution.is_file():
            raise FileNotFoundError(solution)

        if not solution.is_relative_to(run_dir):
            raise ValueError(
                "Selected solution is outside the run directory"
            )

        archive = run_dir / f"{method}_hidden_results.json"

        if archive.exists():
            print("Using archived hidden-test results")
        else:
            # Avoid copying a stale result from an earlier test.
            source = (
                ROOT / "results" / problem_id
                / "hidden_test_results.json"
            )
            source.unlink(missing_ok=True)

            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "src.test_public",
                    "--problem-id",
                    problem_id,
                    "--suite",
                    "hidden",
                    "--solution",
                    str(solution),
                ],
                cwd=ROOT,
                check=True,
            )

            if not source.is_file():
                raise RuntimeError(
                    "Hidden-test result file was not generated"
                )

            shutil.copy2(source, archive)

        tests = read_json(archive)
        passed = int(tests["passed"])
        total = int(tests["total"])

        if total == 0:
            raise ValueError("No hidden tests evaluated")

        if not (0 <= passed <= total):
            raise ValueError("Invalid hidden-test counts")

        if tests.get("complete_evaluation") is False:
            raise ValueError("Hidden evaluation incomplete")

        if tests.get("complete") is False:
            raise ValueError("Hidden evaluation incomplete")

        digest = hashlib.sha256(
            solution.read_bytes()
        ).hexdigest()

        final["strategies"][method] = {
            "selected_solution": str(solution),
            "solution_sha256": digest,
            "public_passed": info["best_public_passed"],
            "public_total": info["best_public_total"],
            "hidden_passed": passed,
            "hidden_total": total,
            "hidden_success": passed == total,
            "tokens_used": info["total_tokens"],
        }

        save_json(final_path, final)

        print(f"Hidden tests: {passed}/{total}")
        print("Tokens:", info["total_tokens"])

    print("\n=== FINAL COMPARISON ===")

    for method, result in final["strategies"].items():
        print(
            f"{method}: "
            f"{result['hidden_passed']}/"
            f"{result['hidden_total']} hidden tests, "
            f"{result['tokens_used']} tokens"
        )

    print("\nSaved:", final_path)


if __name__ == "__main__":
    main()
