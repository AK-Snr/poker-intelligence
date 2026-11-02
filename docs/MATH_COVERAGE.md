# Mathematics, statistics and strategy coverage

Checked against specification phases 02–05 and 07–09. **Not every requested method is implemented.** Passing tests validate the supported cases; they do not establish unrestricted strategic optimality.

| Requirement | Current support | Important limit |
|---|---|---|
| Five/seven-card ranking, ties and split pots | Implemented; independent PokerKit/reference comparisons | Defined seeded sample, not exhaustive seven-card enumeration |
| Combination counts, blockers, known dead cards, remaining deck | Implemented; weighted concrete ranges and joint compatibility | Unknown folded cards remain unknown |
| Equity on every street | Implemented; exact supported heads-up river enumeration, seeded weighted Monte Carlo elsewhere | Exact enumeration on all earlier streets is not implemented |
| Numerical uncertainty, caching, reproducibility | Implemented; standard errors, conservative confidence bounds, deadlines and seeds | Range/model error is separate from sampling error |
| Adaptive precision / variance reduction | Partial: bounded sampling and uncertainty metadata | General adaptive precision and AIVAT are not implemented |
| Draws, redraws and blocker explanations | Exact flop/turn runout category probabilities and next-card category improvement lists | Clean winning outs depend on opponent ranges; category improvement alone is not winning equity |
| Showdown equity versus action EV | Separated explicitly | Default action EV uses conservative check-down/all-call assumptions |
| Opponent statistics | VPIP/PFR, opportunity-counted three/four-bets, flop continuation bets, fold-to-raise, showdown trials, per-position statistics and bet-size distributions; Beta intervals and correction invalidation | Descriptive statistics do not establish a calibrated strategic range model |
| Player memory and range priors | Stable IDs, presets/manual weights, blockers and exact joint Bayesian filtering from declared per-hand action likelihoods; separate public/private conditioning | Automatic learned Hold’em likelihood calibration and drift detection remain incomplete |
| Uncertainty-aware exploitation | Conservative labels and small-sample uncertainty | Kuhn posterior response has exact worst-case constraints and positive gains on separate heldout scripted profiles. Hold’em adaptive strength remains unvalidated |
| CFR, CFR+, DCFR, regret matching, averages | Implemented/tested on Kuhn; sampled Leduc with independent OpenSpiel reference | Not unrestricted no-limit Hold’em |
| Hold’em range-based CFR+ | Concrete public-range heads-up river, configurable bet sizes, exact best response, checkpoint/resume, independent LP reference | Zero-rake one-bet fold/call tree; no re-raises/future streets |
| Position/stack-depth blueprints and interpolation | Experimental all-street sampled CFR checkpoint with strict stack/blind/config matching; all four streets, finite bet sizes and rank/texture buckets | Sparse coverage and no stack interpolation/full strategy family; unseen information sets explicitly fall back |
| Legal check/fold/call/bet/raise decisions | Implemented with sizes, EV, probabilities, assumptions and effective stack limits | Default frequencies are heuristic; no general equilibrium claim |
| Fold equity / response-aware EV | River solver models fold/call responses within its tree | Default heuristic assumes zero fold equity; calibrated broader responses incomplete |
| Implied odds, realisation, bluff/value mix, range/nut advantage, position/future-street optimisation | Exact current made-hand range/nut comparisons, stack/pot diagnostics, and explicit future-payoff/realisation scenarios implemented | Comprehensive strategic future-street optimisation remains incomplete; diagnostics are not equilibrium policies |
| Multiway pots, unequal stacks, all-ins, eligibility, rake | Rules and equity implemented/tested | Multiway strategic EV remains approximate; no multiway equilibrium |
| Tournament levels, antes, elimination, balancing, payouts | Implemented; complete 2–36-player events and checkpoints | Not a full tournament equilibrium policy |
| ICM and tournament objective | Exact up to nine players; bounded sampled ICM above nine; scoped heads-up call/fold policy | Multiway ICM decisions use disclosed fallback |
| Seeded matched hands, seat swaps, bb/100, intervals, variance/drawdown, integrity and latency | Implemented smoke evaluation and reports | Frozen-protocol paired holdout promotion gate is implemented; stronger opponent league and broader holdout programme remain incomplete |
| Deep CFR / neural counterfactual learning | Actual Kuhn external sampling, reservoirs, advantage/average-policy networks and deterministic checkpoints | Experimental; stronger classical baseline retained |
| Public belief representation and neural search | Fixed-policy belief evaluation plus recursive Kuhn self-play/search with private continuation-value learning; exact BR of composed execution | Neural policy is weaker than classical; full Hold’em ReBeL and safe re-solving remain unsupported |

Verification: **235 Python tests** with optional independent OpenSpiel installed; **11 browser tests**; Python/TypeScript checks and production build pass. Research results are in BENCHMARKS.md and artifacts/reports/. These counts are test evidence, not a percentage of research completeness.

## New measured research evidence
All-street Hold’em: 100 iterations, 200 completed traversals, 0 aborts, 2,693 information sets. Evaluation still visits mostly unseen states; the aggressive holdout beats the checkpoint. Exact exploitability is unavailable and full-GTO requests are rejected. No model promotion.

Recursive Kuhn: 134 self-play examples; complete recursive execution (not uniform cutoff continuation) has mean heldout exploitability 0.11343268 versus 0.00024030 for the finite classical full-tree comparator. Neural model not promoted.

Adaptive Kuhn: labelled training data, independent scripted holdout profiles and exact all-deal values. Realisation-equivalent response mixing improves heldout value by 0.19163–0.19960 ante chips/hand while exact worst-case deterioration stays within 0.1 versus baseline. This is a specific Kuhn result, not Hold’em evidence.

A separate 1,000-iteration challenger was tested on 256 fresh paired deals per scripted opponent. It failed the simultaneous improvement gate and did not replace the bundled checkpoint. See [promotion report](../artifacts/reports/holdem-promotion.json). The bounded empirical-Bernstein intervals allocate error across both tails and all three populations, following [Maurer and Pontil, Theorem 4](https://arxiv.org/abs/0907.3740).
