# Independent archived Kuhn strategy reconciliation — 26 November 2026

**Source commit:** `24b0fd66e9d227dec339e19859fe98f7c7249b1f`. Evidence input: `artifacts/reports/cfr.json`. This is an independent arithmetic evaluation of archived strategies, not retraining, a production release check or general Hold'em validation.

## Method

For each saved CFR, CFR+ and discounted CFR policy, all six ordered distinct-card deals in three-card Kuhn poker were enumerated with equal probability. Each policy comprises 12 information sets with two action probabilities each. For each player, all 64 deterministic strategies over their six information sets were enumerated to find a best response to the opponent's fixed mixed policy. Player-zero utility is in ante chips: uncontested pots yield +/-1; a called bet yields +/-2; unchecked showdown yields +/-1.

The independent calculation evaluates the expected player-zero self-play value and computes exploitability as (best player-zero response value minus the minimum player-zero value against player-one best response) / 2, i.e. NashConv/2. All policy rows were checked for finite probabilities in [0,1] and unit sum within 1e-12.

| Archived variant | Reported exploitability | Independent evaluation | Absolute difference |
|---|---:|---:|---:|
| CFR | 0.0001133244578652784 | 0.00011332445786525411 | 2.43e-17 |
| CFR+ | 0.000009632756981764468 | 0.00000963275698175406 | 1.04e-17 |
| DCFR | 0.00002387232533282435 | 0.000023872325332813943 | 1.04e-17 |

All three self-play values also reconcile within 1e-12; maximum observed absolute difference was 5.56e-17. The archived neural experiment's RMSE equals the square root of its reported MSE within 1e-12. No neural model training or out-of-distribution claim was validated.

## Interpretation

The saved small-game policies and reported equilibrium metrics are internally consistent under the stated Kuhn game abstraction. This does not establish the correctness of the training implementation, Leduc or unrestricted Hold'em equilibrium, realised profitability, performance against real opponents or a live-platform capability. The failed promotion tests and explicit limitations remain unchanged. See [benchmarks](BENCHMARKS.md), [mathematical scope](MATH_COVERAGE.md) and [limitations](LIMITATIONS.md).

No archived strategies, numerical outputs or implementation source were changed.

## Fresh source execution — 26 November 2026

The actual repository file `backend/solvers/kuhn.py` was recovered from the authenticated connector and copied into an isolated Linux x86_64 execution directory. Its Git blob SHA-1 was verified byte-for-byte as `049ff682514b27d52ec340178a246ca38d77d2e0` before execution. Python 3.13.5; standard-library-only solver; no network, external services or production data used.

- All three 10,000-iteration training runs (CFR, CFR+, DCFR) were rerun from fresh initial conditions. All archived self-play values and exploitability metrics matched within 1e-12; CFR and CFR+ matched exactly, and the maximum DCFR differences were 5.56e-17 for self-play and 1.39e-17 for exploitability.
- Three analytic equilibrium parameter choices, four terminal accounting cases, uniform-policy expected value and exploitability, strategy probability validity, CFR+ nonnegative regrets, and three checkpoint-resume equivalence/invalid-schema rejection checks passed.
- The isolated Python command exited 0. These were scoped assertions against the exact solver source, not an execution of the complete pytest suite or a full repository checkout.

The earlier statement that the independent arithmetic evaluation was not retraining describes that check alone. This additional source-execution checkpoint independently retrained the Kuhn variants. No broader Hold'em, neural, frontend, native distribution, or full regression-suite acceptance is implied.
