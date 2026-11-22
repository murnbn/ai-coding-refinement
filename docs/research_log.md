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

# 11.22

# Research Log — November 22, 2026

## Project: AI Coding Refinement Under Limited Computational Resources

**Research Question:** Given limited computational resources, when should an AI coding system generate a new solution, and when should it spend resources repairing its existing solution?

### 1. Research Objective

The objective of this project is to compare two strategies for improving AI-generated programming solutions under the same maximum inference-token budget.

**Independent Sampling** generates new solutions independently without using feedback from earlier attempts.

**Test-Guided Refinement** repairs an existing solution using feedback from public test cases.

Both strategies start with the same initial AI-generated solution. Their final candidates are selected based on public-test performance and evaluated using hidden tests.

The main goal is to determine which strategy achieves higher coding correctness under limited computational resources, and identify the conditions under which each strategy is more effective.

### 2. Implementation Progress

I have completed the core experimental pipeline, including:

- LiveCodeBench v6 dataset loading and reproducible problem selection.
- AI model integration through OpenRouter.
- Python solution generation and standardized code extraction.
- Docker-based public- and hidden-test evaluation.
- Independent Sampling and Test-Guided Refinement.
- Paired experiment execution under a token budget.
- API token-usage tracking.
- Automatic experiment checkpointing and recovery.
- Hidden-test evaluation and result aggregation.
- Experiment consistency and solution-hash verification.

The implemented system can run both strategies on the same problem, select their best solutions using public tests, and compare their hidden-test correctness and computational costs.

### 3. GPT-4o Pilot Results

I completed an exploratory pilot involving 12 LiveCodeBench problems: three easy, five medium, and four hard.

The model was `openai/gpt-4o-2024-08-06`.

Each strategy received a maximum allowance of 4,000 tokens, including the initial generation.

**Results:**

| Metric                 | Independent Sampling | Test-Guided Refinement |
| ---------------------- | -------------------: | ---------------------: |
| Fully correct problems |                 1/12 |                   2/12 |
| Full correctness rate  |                 8.3% |                  16.7% |
| Total tokens consumed  |               32,790 |                 27,757 |

Only one problem was solved by refinement but not sampling; there were no sampling-only successes. Both strategies succeeded on one problem, while neither succeeded on ten.

These results were exploratory and were not sufficient to establish a statistically significant advantage.

**Important observations:**

First, four initial solutions passed all public tests, causing both strategies to stop. However, three of these subsequently failed hidden tests. This revealed limitations in public-test coverage.

Second, the model struggled with medium and hard programming problems, resulting in a floor effect. Neither strategy fully solved any of the nine medium or hard tasks.

Third, refinement prompts were often longer because they included existing code and test feedback. Consequently, fewer repair attempts sometimes fit within the same token budget.

### 4. Model Reconsideration

Instead of increasing the token budget, I investigated whether a stronger model could produce a more informative comparison.

I tested GPT-4.1 (2025-04-14) on five previously used development problems.

**Initial generation results:**

| Problem  | Difficulty | Hidden tests passed |
| -------- | ---------- | ------------------: |
| abc391_b | Easy       |               40/40 |
| arc194_a | Medium     |               11/40 |
| abc388_c | Medium     |               40/40 |
| abc391_e | Hard       |               40/40 |
| abc397_f | Hard       |               34/40 |

GPT-4.1 achieved full correctness on three of the five calibration problems, including a medium- and a hard-difficulty problem.

These were individual model generations, not controlled sampling-versus-refinement comparisons. One generation also exceeded the experimental output cap and therefore cannot be interpreted as a controlled result.

### 5. GPT-4.1 Controlled Experiment

I conducted a paired experiment using GPT-4.1 on `arc194_a`, Operations on a Stack.

Both strategies started from the same initial solution, which passed 1/3 public tests.

Independent Sampling generated two additional candidates, but neither improved the public-test score.

Test-Guided Refinement also attempted two repairs, neither improving the public-test score.

**Final results:**

| Metric              | Sampling | Refinement |
| ------------------- | -------: | ---------: |
| Best public score   |      1/3 |        1/3 |
| Hidden tests passed |     8/40 |       8/40 |
| Tokens consumed     |    2,311 |      3,363 |
| Full correctness    |       No |         No |

This experiment showed that GPT-4.1 still generates incorrect solutions that could potentially benefit from additional attempts, while operating within the chosen 4,000-token budget.

Neither strategy successfully improved the solution in this particular run.

### 6. Final Model Selection

I selected **GPT-4.1 (2025-04-14)** for the main experiment.

The decision was based on its stronger initial coding performance on the development set, its ability to solve some medium and hard problems, and its continued potential for improvement through additional attempts.

The token budget remains fixed at 4,000 tokens per strategy.

The model selection was informed by exploratory data; all previously used development and calibration problems will be excluded from the main evaluation.

### 7. Frozen Main Experiment Configuration

The main experiment will use:

- **Model:** GPT-4.1 (2025-04-14).
- **Dataset:** LiveCodeBench v6, pinned revision.
- **Language:** Python 3.
- **Maximum inference tokens:** 4,000 per strategy.
- **Maximum additional attempts:** Two.
- **Maximum completion tokens per request:** 1,200.
- **Temperature:** 0.7.
- **Main dataset:** 30 new problems, with 8 easy, 12 medium, and 10 hard.
- **Repeated trials:** Three paired trials per problem.
- **Primary metric:** Whether the selected solution passes every available hidden test.
- **Secondary metrics:** Actual tokens, partial correctness, attempts, and runtime.

Both methods will start from the same initial solution in every trial.

The method with the most public tests passed selects its best candidate; ties are resolved by selecting the earliest candidate.

Hidden-test feedback will not be used during generation, refinement, or candidate selection.

The experiment uses equal maximum token allowances rather than forcing identical actual token consumption.

### 8. Planned Analysis

The main analysis will compare full hidden-test success rates across paired trials.

I will report how often both strategies succeed, only sampling succeeds, only refinement succeeds, or neither succeeds.

Secondary analysis will examine actual token consumption, initial-solution correctness, difficulty levels, and cases where the initial solution failed public tests.

Because repeated trials on the same problem are not independent observations, the statistical analysis will also account for grouping by problem.

### 9. Limitations

The experimental evaluator is a custom Docker-based implementation and has not been fully established as equivalent to the official LiveCodeBench judge.

A process-level runtime timeout still needs validation for Python programs that start worker threads. The current timer is signal
