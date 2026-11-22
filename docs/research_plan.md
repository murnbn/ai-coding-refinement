# Capstone Research Plan

## Research Question

Does fixing an AI-generated solution work better
than generating a new one under the same token budget?

## Hypothesis

Test-guided refinement will achieve a higher
hidden-test success rate than independent sampling.

## Experimental Methods

### Method A: Independent Sampling

1. Generate an initial solution.
2. Run public tests.
3. If the solution fails, generate a new independent solution.
4. Repeat within the token budget.
5. Select the best solution using public tests.

### Method B: Test-Guided Refinement

1. Start from the same initial solution.
2. Run public tests.
3. Provide the code and failing-test feedback to the model.
4. Ask the model to repair its solution.
5. Repeat within the token budget.
6. Select the best solution using public tests.

## Controlled Variables

- Same AI model
- Same coding problems
- Same shared initial solution per paired trial
- Same public tests
- Same maximum token budget
- Same execution limits
- Same final hidden-test evaluation

## Token Budget

Count input and output tokens for all model calls,
including the shared initial generation.
Choose the budget after the pilot.
Record actual token usage separately.

## Evaluation Metrics

Primary: Percentage passing all hidden tests.

Secondary:

- Total tokens used
- Number of generated solutions or repairs
- Public-test performance

## Experimental Size

Pilot: 10-15 coding problems
Main experiment: Approximately 30 problems
Trials: 3 per problem

## Dataset

LiveCodeBench (exact version and problems to be finalized).

## Candidate Selection

Select the candidate passing the most public tests.
Break ties using the earliest candidate.

## Expected Contribution

Provide empirical evidence comparing independent
sampling and test-guided code refinement under an
equal maximum inference-token budget.

## 11.18

Experiment 001 — Single-Solution Validation

Problem: abc387_c — Snake Numbers (Medium)

Model: qwen/qwen-2.5-coder-32b-instruct

Generation: 345 input tokens, 149 output tokens

Observation: The generated solution contains an apparent Python syntax error and an inefficient brute-force approach.

Testing:
Problem: abc387_c
Public tests: 3

Running public test 1...
Status: runtime_error
Error: File "/work/solution.py", line 12
count += 1return count
^
SyntaxError: invalid decimal literal

Running public test 2...
Status: runtime_error
Error: File "/work/solution.py", line 12
count += 1return count
^
SyntaxError: invalid decimal literal

Running public test 3...
Status: runtime_error
Error: File "/work/solution.py", line 12
count += 1return count
^
SyntaxError: invalid decimal literal

--- Final Summary ---
Public tests passed: 0/3
Saved: public_test_results.json

Purpose: Verify that our testing framework can detect invalid AI-generated solutions.

EXCLUDED_PROBLEMS = [
"abc387_b",
"abc387_c",
"abc397_a",
"abc390_d",
"abc388_d",
"arc193_d",
"abc393_d",
]
