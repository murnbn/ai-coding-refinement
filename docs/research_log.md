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

## November 19, 2026 — Model Selection

**Objective:** Select a suitable fixed AI model for comparing independent sampling and test-guided refinement.

**Models evaluated:**

- Qwen 2.5 Coder 32B Instruct
- GPT-4o mini (2024-07-18)
- GPT-4o (2024-08-06)

**Calibration dataset:** Five LiveCodeBench v6 problems consisting of one easy, two medium, and two hard tasks.

**Results:**

- GPT-4o mini passed all public tests on 1 of 5 problems.
- GPT-4o passed all public tests on 3 of 5 problems.
- Both models failed the hard problem Magnets.
- Qwen repeatedly produced malformed Python during earlier diagnostics.

**Decision:** Select GPT-4o (2024-08-06) as the primary model for the research experiment.

**Rationale:** GPT-4o demonstrated stronger performance on the small calibration set while retaining failures that may be improved through sampling or refinement. The calibration evidence is limited and is not treated as final benchmark accuracy.

**Next steps:** Standardize code extraction, implement equal maximum token-budget enforcement, and run paired experimental trials.

**Research note:** All debugging and model-calibration problems will be excluded from the final evaluation.
