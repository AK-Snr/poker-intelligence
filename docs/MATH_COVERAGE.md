# Mathematics, statistics and strategy coverage

Checked against specification phases 02–05 and 07–09. **Not every requested method is implemented.** Passing tests validate the supported cases; they do not establish unrestricted strategic optimality.

| Requirement | Current support | Important limit |
|---|---|---|
| Five/seven-card ranking, ties and split pots | Implemented; independent PokerKit/reference comparisons | Defined seeded sample, not exhaustive seven-card enumeration |
| Combination counts, blockers, known dead cards, remaining deck | Implemented; weighted concrete ranges and joint compatibility | Unknown folded cards remain unknown |
| Equity on every street | Implemented; exact supported heads-up river enumeration, seeded weighted Monte Carlo elsewhere | Exact enumeration on all earlier streets is not implemented |
| Numerical uncertainty, caching, reproducibility | Implemented; standard errors, conservative confidence bounds, deadlines and seeds | Range/model error is separate from sampling error |
| Adaptive precision / variance reduction | Partial: bounded sampling and uncertainty metadata | General adaptive precision and AIVAT are not implemented |
| Draws, redraws and blocker explanations | Card outcomes are counted by equity | Dedicated comprehensive draw/redraw reporting is incomplete |
| Showdown equity versus action EV | Separated explicitly | Default action EV uses conservative check-down/all-call assumptions |
| VPIP, PFR, raising, fold-to-bet statistics | Persistent hand-counted Beta posteriors, sample sizes and credible intervals; correction invalidation | Comprehensive three/four-bets, continuation bets, position-specific inference and bet-size distributions remain incomplete |
| Player memory and range priors | Stable IDs, presets/manual weights and blocker-aware ranges | Preflop action likelihoods are heuristic; calibrated postflop Bayesian inference/drift detection remains incomplete |
| Uncertainty-aware exploitation | Conservative labels and small-sample uncertainty | Independently proven robust adaptive strategy improvement remains incomplete |
| CFR, CFR+, DCFR, regret matching, averages | Implemented/tested on Kuhn; sampled Leduc with independent OpenSpiel reference | Not unrestricted no-limit Hold’em |
| Hold’em range-based CFR+ | Concrete public-range heads-up river, configurable bet sizes, exact best response, checkpoint/resume, independent LP reference | Zero-rake one-bet fold/call tree; no re-raises/future streets |
| Position/stack-depth blueprints and interpolation | Not fully implemented | River checkpoint is scoped to its game, not a full preflop/postflop blueprint family |
| Legal check/fold/call/bet/raise decisions | Implemented with sizes, EV, probabilities, assumptions and effective stack limits | Default frequencies are heuristic; no general equilibrium claim |
| Fold equity / response-aware EV | River solver models fold/call responses within its tree | Default heuristic assumes zero fold equity; calibrated broader responses incomplete |
| Implied odds, realisation, bluff/value mix, range/nut advantage, position/future-street optimisation | Not comprehensively implemented | No claim these are solved by raw showdown equity |
| Multiway pots, unequal stacks, all-ins, eligibility, rake | Rules and equity implemented/tested | Multiway strategic EV remains approximate; no multiway equilibrium |
| Tournament levels, antes, elimination, balancing, payouts | Implemented; complete 2–36-player events and checkpoints | Not a full tournament equilibrium policy |
| ICM and tournament objective | Exact up to nine players; bounded sampled ICM above nine; scoped heads-up call/fold policy | Multiway ICM decisions use disclosed fallback |
| Seeded matched hands, seat swaps, bb/100, intervals, variance/drawdown, integrity and latency | Implemented smoke evaluation and reports | Strong independent opponent league, formal model promotion and full holdout programme incomplete |
| Deep CFR / neural counterfactual learning | Actual Kuhn external sampling, reservoirs, advantage/average-policy networks and deterministic checkpoints | Experimental; stronger classical baseline retained |
| Public belief representation and neural search | Fixed-policy Kuhn belief evaluation/search, heldout/OOD/depth tests | Full ReBeL and safe neural subgame re-solving are not implemented |

Verification: **188 Python tests** with optional independent OpenSpiel installed; **9 browser tests**; Python/TypeScript checks and production build pass. Research results are in BENCHMARKS.md and artifacts/reports/. These counts are test evidence, not a percentage of research completeness.
