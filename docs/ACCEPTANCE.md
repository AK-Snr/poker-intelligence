# Acceptance register

Status is scoped to tested behavior. **The master specification and initial integrated Definition of Done are not fully satisfied**, particularly the Hold'em strategic solver requirements. Planned or partial capabilities are not presented as complete.

| Phase | Status | Verified evidence | Remaining scope |
|---|---|---|---|
| 00 Foundation | Verified local baseline | Frozen Python/npm locks; make check; independent clean Python3.12 install/build; architecture and ledgers | CI hosting/standalone distribution not configured |
| 01 Rules | Verified supported hand scope; phase partial | tests/unit/test_game.py; tests/property/test_accounting.py; 2–6 seats, integer bets, rotations, all-ins, side pots, ties, corrections | Arbitrary live accounting changes; see tested table lifecycle below |
| 02 Mathematics | Verified implemented scope; phase partial | tests/reference/test_cards.py; tests/unit/test_equity.py; exact river, weighted joint MC, blockers, confidence and cache | Exact earlier-street enumeration, richer draw/blocker reports and variance reduction |
| 03 Beliefs | Verified descriptive baseline; phase partial | tests/unit/test_beliefs.py; tests/unit/test_inference.py; tests/integration/test_profiles.py; SQLite, Beta intervals, identity and corrections | Full action-conditioned postflop inference; 3/4-bets/c-bets; independently proven adaptive improvement |
| 04 CFR | Verified small-game foundation; phase partial | Kuhn/Leduc independent references; river CFR+ exact best response and LP oracle | Full no-limit action trees, future streets, stack-depth interpolation |
| 05 Decisions | Verified legal approximate baseline; phase partial | tests/unit/test_decisions.py; adversarial simulated sessions; shared API/service | Future streets, full range/nut advantage and calibrated exploitative mixture |
| 06 Copilot | Verified supported workflow; phase partial | 9 isolated browser tests; desktop/mobile screenshots; real save/replay/settlement/undo/import | Arbitrary mid-hand accounting edits, individual-combination editor, richer range-vs-range/sensitivity views |
| 07 Lab | Verified reproducible smoke lab; phase partial | 300 HU and 120 six-seat hands, seat swaps, seeds, pair-clustered intervals, no integrity/action failures | Strong independent holdouts, formal splits, model promotion process, AIVAT |
| 08 Neural | Experimental partial implementation | Actual Kuhn Deep CFR, independent OpenSpiel policy checks, public-belief heldout/OOD/depth reports | Full ReBeL and safe subgame re-solving; stronger policy validation |
| 09 Expansion | Verified bounded tournament engine | Tournament accounting/recovery tests; 36-player completion; exact/sampled ICM | Validated full multiway/tournament strategy |
| 10 Performance | Verified measured local workloads; phase partial | performance.json P50/P95/P99; separate profile capture; Fast/Deep sample choices | Startup/memory/concurrency characterization; hard deadline scheduler/native optimization if justified |
| 11 Adapter | Verified local mock contract; external blocked | LocalAdapter full sessions; hidden-information invariance; stale/repeated ack tests | External platform permission and supported interface |
| 12 Release | Verified source and local standalone bundle | make check/e2e; dependency audits; clean installation; user/developer docs | Developer ID signing/notarisation; full research-phase acceptance |

## Quality gates
- **A Mathematical correctness:** passes the defined evaluation, equity and pot accounting tests; broader exhaustive checks remain out of scope.
- **B Game integrity:** zero violations in the defined property and simulation suites; cash-table lifecycle covered by atomic recovery and browser tests.
- **C Strategy validity:** small-game CFR validated and Hold'em approximation labels enforced; no no-limit equilibrium validation.
- **D Interface:** important supported inputs and complete-hand workflow pass browser tests; advanced editing gaps remain explicit.
- **E Reliability:** local revision/idempotency/recovery controls tested; real transport and hard real-time guarantees incomplete.
- **F Honesty:** actual reports and unresolved scope retained. No permission, guaranteed profit or research-scale claim is invented.

Reproduction commands and precise verification scope: VALIDATION.md. Numerical evidence: BENCHMARKS.md and artifacts/reports/*.json.

## Advanced delivery
- Cash-table lifecycle: persistent six physical seats, stable IDs, queued join/replace/edit/leave/sit-out/return, explicit hero selection, automatic absent-player folds, atomic next-hand stacks/dealer rotation and recovery.
- River CFR+: concrete public ranges, card compatibility, legal conditional action EV, resumable checkpoint, exact best response and independent normal-form LP checks. Guarantees apply to its zero-rake one-bet abstraction.
- Deep CFR: actual Kuhn external sampling, weighted reservoirs, advantage and average-policy networks, deterministic checkpoint continuation and independent OpenSpiel evaluation. Public-belief neural evaluation includes held-out/OOD and depth checks; full ReBeL remains open.
- Tournament engine: 2–36 players, carried stacks, levels/antes, balancing, eliminations/ties/prizes, payout-aware scoped policy, exact/sampled ICM, import/export and restart recovery.
- Loopback HTTP mock: socket transport, actor-only observations, revision and idempotency checks. Real platforms remain permission-blocked.
- Standalone Apple Silicon app/DMG: frozen runtime, native menus, startup/retry, import/export panels and local data folder. Developer ID/notarisation require owner credentials.

Unrestricted Hold’em solving, full ReBeL, calibrated adaptive strength and public distribution signing are not claimed complete.

## Strategy expansion0.3
Added genuine sampled all-street short-stack heads-up CFR and strict compatible checkpoint lookup; opportunity-counted extended opponent statistics; exact declared-likelihood joint Bayesian filtering; public range/nut and draw diagnostics; explicit future-payoff sensitivity; recursive Kuhn private-value learning/strategy search; exact constrained adaptive response and separate holdouts. **Unrestricted Hold’em GTO remains unverified.** Strict full-GTO requests fail rather than fall back. See MATH_COVERAGE.md for the remaining scope.
