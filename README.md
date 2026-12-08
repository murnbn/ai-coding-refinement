# Repair or Restart? AI Coding Under a Fixed Token Budget

**Computer Science Capstone · December 2026**

> **Research question:** Given limited computational resources, when should an AI coding system generate a different solution, and when should it spend those resources repairing its existing one?

This repository contains a reproducible Python experiment comparing two ways of recovering from incorrect AI-generated code: **independent sampling (restart)** and **test-guided refinement (repair)**. It also contains an exploratory follow-up comparing **detailed** and **compact** public-test feedback.

The main result is modest: repair achieved **86/150 fully correct solutions (57.3%)**, compared with **83/150 (55.3%)** for restart. The observed advantage was **+2.0 percentage points**, but the uncertainty interval includes zero, so the study does **not** establish that repair is generally superior.

## 1. How the strategies work

Both strategies start with **the same initial Python program** in each paired trial.

| | Independent sampling (restart) | Test-guided refinement (repair) |
|---|---|---|
| Next model prompt | Original problem, without previous code or failure feedback | Original problem, current code, and failed public-test feedback |
| Goal | Explore a new solution | Fix an existing solution |
| Allowed extra generations | Up to 2 | Up to 2 |
| Maximum inference budget | 4,000 tokens per strategy | 4,000 tokens per strategy |
| Candidate selection | Highest public-test score; earliest candidate wins ties | Same rule |
| Final evaluation | Hidden tests | Hidden tests |

The 4,000-token limit includes the shared initial generation and all input/output tokens associated with that strategy. **Equal caps do not imply equal actual token usage.** Each strategy selects its *own* best candidate using public tests; **both selected candidates** are then independently evaluated on hidden tests. Hidden tests are never included in repair prompts or used to select candidates.

### Public tests, hidden tests, and automatic feedback

The problems and their public and private test cases come from **LiveCodeBench** (a benchmark drawing on competitive-programming tasks, including AtCoder). The public test runner executes model-generated Python with public inputs and compares the actual output with the expected output. Failed cases, including input, expected/actual output, and available execution errors, become **automatically generated repair feedback**; a human does not manually supply the correction. Hidden cases are withheld from candidate generation and selection and used only for final scoring.

## 2. Experimental setup

| Setting | Value |
|---|---|
| Benchmark | LiveCodeBench `code_generation_lite`, `v6` |
| Dataset revision | `0fe84c3912ea0c4d4a78037083943e8f0c4dd505` |
| Model | `openai/gpt-4.1-2025-04-14` via OpenRouter |
| Temperature | `0.7` |
| Language | Python 3 |
| Problem sample | 30 problems: 8 easy, 12 medium, 10 hard |
| Repetitions | 5 complete paired trials per problem = **150 paired trials** |
| Max extra generations | 2 per strategy |
| Output cap | 1,200 tokens per model request |
| Inference cap | 4,000 tokens per strategy, including shared initial |
| Primary metric | **Full hidden-test correctness**: pass every available hidden test |
| Other metrics | Tokens, public scores, attempts, partial hidden scores, difficulty subgroups |

Each repetition begins with a **new initial generation**, but the two strategies within that repetition share that same initial code. Five repetitions per problem measure variability in stochastic generations; they do **not** turn 30 problems into 150 independent problems.

The initial frozen protocol planned **three** repetitions per problem (90 trials). The study was subsequently expanded to **five** repetitions (150 trials), keeping the main settings fixed. The main experiment's recorded source commit is `1310cc5454f04707b4aabb676d282d0adc7a25a2`.

## 3. Main experiment results (150 paired trials)

| Metric | Restart | Repair |
|---|---:|---:|
| Fully correct | **83/150 (55.3%)** | **86/150 (57.3%)** |
| Mean tokens per trial | **1,460.5** | **1,580.3** |
| Easy | 40/40 | 40/40 |
| Medium | 37/60 | 38/60 |
| Hard | 6/50 | 8/50 |

- **Accuracy difference (repair − restart): +2.00 percentage points.**
- **95% problem-cluster bootstrap interval: −1.33 to +5.33 percentage points.** The interval contains zero; the result is statistically inconclusive.
- Repair used approximately **119.8 more tokens per trial**, or **8.2%** more than restart, on average.
- First 90 trials: restart **48/90**, repair **51/90**. Added 60 trials: **35/60** for each strategy. The extra repetitions reduced the observed overall advantage.

### Why are the totals 83 and 86 if only 63 initial solutions failed public tests?

Of the 150 initial solutions, **87 passed all public tests** and both strategies stopped. Of those 87, **77 also passed all available hidden tests**; the other **10 failed at least one hidden test**.

The remaining **63 initially public-failing trials** could trigger repair or restart. Among those, restart ended with **6/63** fully correct and repair with **9/63**. Consequently:

- Restart: **77 + 6 = 83/150**.
- Repair: **77 + 9 = 86/150**.

This distinction matters: **overall pipeline accuracy** uses 150 trials, while the **conditional recovery comparison** focuses on the 63 trials where the initial solution failed public tests.

### Code-level case studies

- **`abc399_f/main-t02` — repair succeeds:** The initial program used an incorrect inverse-factorial calculation. The selected repair corrected the calculation and scored **40/40 hidden tests**; restart scored **9/40**.
- **`abc394_c/main-t05` — restart succeeds:** A string-replacement implementation failed to revisit a newly created `WA` pattern. A fresh solution handled the repeated replacement correctly, scoring **40/40 hidden tests** versus **39/40** for repair.
- **`abc397_b/main-t05` — public tests can mislead:** Both selected candidates passed **3/3 public tests**, but restart passed **16/40 hidden tests** while repair passed **40/40**.

These examples illustrate specific failure modes; they were identified after observing results and do not validate a predictive rule for choosing repair or restart.

## 4. Exploratory follow-up: original vs. compact feedback

**Motivation:** Detailed repair feedback consumes input tokens. Would shortening the feedback leave more of the fixed budget for useful repairs?

The follow-up reused the **same 63 initially public-failing trials**, from **17 distinct problems**, and each trial's exact initial solution. Model, temperature, budgets, maximum repairs, and public-test-based selection stayed fixed. The feedback presentation changed:

| | Original feedback | Compact feedback |
|---|---|---|
| Format | Indented JSON | Concise plain text |
| Failed cases included | Up to 3 | Up to 2 |
| Test fields | Longer input/output/error fields | Shorter, truncated fields |

### Follow-up results

| Metric | Original | Compact |
|---|---:|---:|
| Fully correct | **9/63 (14.3%)** | **6/63 (9.5%)** |
| Mean tokens per trial | **2,932.8** | **2,947.5** |
| Additional repairs generated | 88 | 89 |
| Public scores improved over initial | 17 | 19 |

Compact minus original was **−4.76 percentage points**, with a **95% problem-cluster bootstrap interval of −17.39 to +3.39 points**. Of the 63 paired outcomes, **5 succeeded under both variants**, **4 under original only**, **1 under compact only**, and **53 under neither**.

**Interpretation:** Shorter feedback did not improve aggregate accuracy or total token use in this exploratory sample. Because the intervention changed formatting, truncation, and the number of failures shown simultaneously—and model outputs are stochastic—this is not a clean causal estimate of feedback length alone.

## 5. Repository workflow and reproducibility

The repository contains source code for loading benchmark tasks, generating model completions, running public tests, comparing strategies, saving checkpoints, evaluating the final selected candidates, and analyzing completed runs.

Important paths used in this project include:

```text
src/
  test_public.py               # Run the selected public or hidden test suite
  output_checker.py            # Match expected and actual outputs
  independent_sampling.py      # Early sampling prototype
  test_guided_refinement.py    # Early refinement prototype

results/
  paired/<problem-id>/main-t01...main-t05/
                               # Saved main paired-trial artifacts
  compact_feedback/<problem-id>/<trial-id>/
                               # Saved compact-feedback follow-up
  analysis/
    analyze_five_trials.py
    compact_refinement.py
    finalize_compact_feedback.py
    analyze_compact_comparison.py
```

> Some earlier development and diagnostic scripts may also exist in `src/` or `results/analysis/`. The layout above identifies the key scripts and saved outputs; the precise contents of your current branch should be checked before reproducing a full paid experiment.

### Read-only analysis of existing results

From the repository root, with the project virtual environment already installed:

```bash
.venv/bin/python results/analysis/analyze_five_trials.py --check-only
.venv/bin/python results/analysis/analyze_compact_comparison.py --self-test
.venv/bin/python results/analysis/analyze_compact_comparison.py --check-only
```

These checks validate saved artifacts **without running models or public/hidden tests**. To regenerate the compact-feedback comparison reports from completed results:

```bash
.venv/bin/python results/analysis/analyze_compact_comparison.py
```

This creates the comparison report, statistics JSON, and per-trial CSV in `results/analysis/`. Generating *new* model attempts is a separate procedure that uses OpenRouter credentials and may incur cost; the commands above do not require them.

### Reproducibility notes

- Preserve the pinned benchmark revision, model/version, saved initial candidates, generation prompts, evaluator configuration, and selected solution hashes.
- Keep public-test selection separate from hidden-test evaluation to prevent leakage.
- Account for repeated trials sharing the same problem by using **problem-clustered** uncertainty analysis rather than treating all trials as independent tasks.
- Hidden coverage is uneven: **two** problems have only **one** available hidden test per trial; other main-study problems have **40**.
- Avoid publishing API keys, local secrets, or other credentials. Do not commit `.env` files.

## 6. Development history and limitations

The project began as a small AI self-refinement prototype. Early pilots using Qwen 2.5 Coder 32B sometimes returned malformed Python (for example, `count += 1return count`), which made it necessary to diagnose model output and strengthen the local testing and logging system. The repository was rebuilt into a cleaner experiment with a fixed model, benchmark revision, budget, candidate-selection rule, and saved checkpoints. The main study was expanded from three to five repeats per problem before the final analysis.

Key limitations are **one main model**, **30 distinct benchmark problems**, **limited public-test coverage**, **uneven hidden-test coverage**, stochastic completions, and the distinction between a shared **maximum** budget and equal actual compute. The compact-feedback comparison is exploratory and should not be interpreted as a definitive causal test.

## 7. Conclusion

Neither repair nor restart proved universally superior. Refinement showed a small but statistically inconclusive overall advantage at somewhat higher mean token cost. In the follow-up, merely shortening failure feedback did not deliver a reliable improvement. The results suggest that a future coding agent might benefit from **adapting its decision to the error type, test evidence, and remaining budget**, rather than always repairing or always restarting. **Such an adaptive controller was proposed as future work, not implemented or validated in this study.**

## References

1. LiveCodeBench, official project: <https://livecodebench.github.io/> and dataset/repository documentation: <https://github.com/LiveCodeBench/LiveCodeBench>.
2. Madaan et al., **Self-Refine: Iterative Refinement with Self-Feedback**, *NeurIPS*, 2023. <https://proceedings.neurips.cc/paper_files/paper/2023/hash/91edff07232fb1b55a505a9e9f6c0ff3-Abstract-Conference.html>.
3. Shinn et al., **Reflexion: Language Agents with Verbal Reinforcement Learning**, *NeurIPS*, 2023. <https://papers.neurips.cc/paper_files/paper/2023/hash/1b44b878bb782e6954cd888628510e90-Abstract-Conference.html>.

---

*Project status: main experiment and compact-feedback extension completed and analyzed. The reported results are based on saved experimental artifacts; no model fine-tuning was performed.*
