# Measured results

Actual local runs; exact reproducible inputs and model metadata are retained in the linked JSON reports. Winnings against uncalibrated scripted opponents do not establish profitability.

## Small-game strategy
| Game / algorithm | Iterations | Exact exploitability (NashConv/2) | First-player self-play value |
|---|---:|---:|---:|
| Kuhn cfr | 10,000 | 0.000113324 | -0.055563518 |
| Kuhn cfr+ | 10,000 | 0.000009633 | -0.055555559 |
| Kuhn dcfr | 10,000 | 0.000023872 | -0.055555560 |
| Leduc sampled CFR | 100,000 | 0.02643423 | -0.090025023 |

Kuhn's known equilibrium value is −1/18. Leduc's uniform-policy exploitability was 2.37361111; at 10k sampled iterations the intermediate measured exploitability was 0.0801027, decreasing to the 100k result above. OpenSpiel 2.0.2 independently evaluated the Leduc policy and matched all 120 ordered deals, 4,320 decision states and 5,880 terminal states. This does not imply Hold'em equilibrium quality. The native reference CFR200 run uses a different work budget and is not a speed-normalised comparison.

Reports: [Kuhn](../artifacts/reports/cfr.json), [Leduc](../artifacts/reports/leduc.json).

## Neural value experiment
Kuhn value regression, seed 17, 960 training / 240 synthetic heldout examples: MSE **0.006866**, compared with **0.045953** for a per-card constant baseline and **0** for exact classical evaluation. Maximum absolute prediction error was 0.4873. This experiment is not Deep CFR/ReBeL, has no out-of-distribution or policy-strength result, and is not promoted over exact classical values.

## Complete-hand simulation
Model: `holdem-showdown-heuristic-v2`; seed 20261031; 100bb stacks reset every hand; two hands per paired deal with hero seats swapped. Nine scripted opponent archetypes are deliberately simple and uncalibrated. CI uses a normal approximation clustered by paired deal. These results are smoke/integrity evidence, not a strong-opponent evaluation.

| Format | Hands | Diagnostic bb/100 | Approximate 95% interval | Illegal actions | Integrity failures |
|---|---:|---:|---|---:|---:|
| Heads-up | 300 | 859.67 | [538.54, 1180.79] | 0 | 0 |
| Six seats | 120 | 1272.50 | [-537.99, 3082.99] | 0 | 0 |

Reports: [heads-up](../artifacts/reports/simulation.json), [six seats](../artifacts/reports/simulation-six-handed.json). This mixed-population small sample has no validated champion/challenger promotion result.

## Local decision latency
Warm in-process preflop workloads, two and six seats, seeds 0–29 (60 calls/mode). Times below exclude a separate cProfile capture, browser and network. Some repeat inputs may use the bounded equity cache. Hardware: Apple Silicon macOS; Python 3.14.7. Performance is independent of strategy quality.

| Mode | Requested samples | P50 ms | P95 ms | P99 ms | Maximum ms | Local target ms |
|---|---:|---:|---:|---:|---:|---:|
| Fast | 1,000 | 17.46 | 50.27 | 50.53 | 50.57 | 1000 |
| Deep | 10,000 | 166.48 | 541.65 | 644.78 | 677.76 | 3000 |

Both documented measured workload targets passed. Deadline checks are cooperative and do not constitute a hard real-time guarantee. The profiler points to repeated hand evaluation as the main numerical workload; no native component was justified for this baseline. [Performance report](../artifacts/reports/performance.json).

## Verification and audit
Advanced verification is recorded in VALIDATION.md; the original baseline passed 81 Python tests and five browser tests. A separate clean Python3.12 installation and production frontend build succeeded. Dependency scans report zero known Python/frontend vulnerabilities for audited versions; this is not a guarantee against undisclosed issues. See [validation scope](VALIDATION.md).

## Advanced measured runs
- River CFR+, 500 iterations, full concrete uniform ranges on the fixed board: exact abstraction exploitability **0.0014469075**, first-player value **−0.24677121**. One-bet river tree, not unrestricted Hold’em. [Report](../artifacts/reports/river.json).
- Actual Kuhn Deep CFR, 100 iterations / 128 traversals: exact exploitability **0.02457665**, value **−0.05326218**, independently matched by OpenSpiel. Classical CFR+ remains stronger. Public-belief heldout RMSE at depth 0/1/2/3: **0.07525 / 0.03139 / 0.01363 / 0**; OOD **0.48813 / 0.25558 / 0.08801 / 0**. [Report](../artifacts/reports/deep-cfr.json).
- Complete 12-player tournament, seed42: **24 hands**, **1,200 chips conserved**, **200/200 prize units allocated**. [Checkpoint/report](../artifacts/reports/tournament.json). Separate tests complete a 36-player field.

## Strategy expansion0.3
- [All-street Hold’em](../artifacts/reports/holdem-cfr.json):100 iterations,200 completed external-sampling traversals, 0 aborted,2,693 information sets. Mostly unseen evaluation states use a labelled uniform fallback. The aggressive holdout beats this checkpoint; no strength/equilibrium claim or promotion.
- [Recursive public-belief learning](../artifacts/reports/recursive-belief.json):134 Kuhn self-play examples. Exact BR of composed recursive execution: mean heldout exploitability0.11343268, versus0.00024030 for classical full-tree CFR. No promotion.
- [Adaptive response](../artifacts/reports/adaptive-kuhn.json): separate scripted holdouts show exact expected-value gains0.19163–0.19960 ante chips/hand. Exact worst-case floor−0.15555949 is within0.1 of baseline−0.05559488. Realization-equivalent mixing is used; this result applies only to Kuhn.

A 1,000-iteration challenger (19,668 information sets, 2,000 completed traversals, 0 aborts) was compared on a new 256-deal paired holdout protocol. Candidate-minus-baseline mean gains: uniform +0.12891, check/call −0.06641, aggressive +0.43750 chips/hand. All simultaneous bounded confidence intervals include zero; **promotion rejected**. The bundled 100-iteration checkpoint remains experimental. [Frozen comparison](../artifacts/reports/holdem-promotion.json).
