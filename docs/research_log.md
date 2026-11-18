# Capstone Research Log

## Experiment 001 — Docker Runner Validation

**Date:** November 18, 2026

**Objective:** Verify that the evaluation system can execute AI-generated code inside Docker and detect incorrect solutions.

**Model:** qwen/qwen-2.5-coder-32b-instruct

**Dataset:** LiveCodeBench v6

**Problem:** abc387_c — Snake Numbers (Medium)

### Generation Results

- Input tokens: 345
- Output tokens: 149
- Total tokens: 494

### Public Test Results

- Tests passed: 0/3
- Error: `SyntaxError: invalid decimal literal`
- Cause: The generated solution contained `count += 1return count`, which is invalid Python syntax.

### Observation

The Docker runner executed the testing procedure and captured the Python error from all three public tests. This confirms that the runner can report an invalid solution, but it does not yet establish that the evaluator correctly handles passing solutions or all LiveCodeBench output formats.

### Next Validation

- [ ] Verify that a known-correct solution passes.
- [ ] Verify that an incorrect solution fails.
- [ ] Compare the evaluator's behavior with LiveCodeBench's official checking rules.
- [ ] Add held-back evaluation for final candidate scoring.
