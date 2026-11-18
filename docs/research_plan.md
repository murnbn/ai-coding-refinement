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
