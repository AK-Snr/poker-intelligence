# Acceptance register

Status is scoped to tested behavior. **The master specification and initial integrated Definition of Done are not fully satisfied**, particularly the Hold'em strategic solver requirements. Planned or partial capabilities are not presented as complete.

| Phase | Status | Verified evidence | Remaining scope |
|---|---|---|---|
| 00 Foundation | Verified local baseline | Frozen Python/npm locks; make check; independent clean Python3.12 install/build; architecture and ledgers | CI hosting/standalone distribution not configured |
| 01 Rules | Verified supported hand scope; phase partial | tests/unit/test_game.py; tests/property/test_accounting.py; 2–6 seats, integer bets, rotations, all-ins, side pots, ties, corrections | Continuous table lifecycle, disconnect/sit-out/seat event protocol |
| 02 Mathematics | Verified implemented scope; phase partial | tests/reference/test_cards.py; tests/unit/test_equity.py; exact river, weighted joint MC, blockers, confidence and cache | Exact earlier-street enumeration, richer draw/blocker reports and variance reduction |
| 03 Beliefs | Verified descriptive baseline; phase partial | tests/unit/test_beliefs.py; tests/unit/test_inference.py; tests/integration/test_profiles.py; SQLite, Beta intervals, identity and corrections | Full action-conditioned postflop inference; 3/4-bets/c-bets; independently proven adaptive improvement |
| 04 CFR | Verified small-game foundation; phase partial | Kuhn tests/report; Leduc exhaustive OpenSpiel comparison and exact exploitability report | Heads-up no-limit abstractions, stack-depth blueprints/interpolation |
| 05 Decisions | Verified legal approximate baseline; phase partial | tests/unit/test_decisions.py; adversarial simulated sessions; shared API/service | Response-aware EV, future streets, full range/nut advantage and calibrated exploitative mixture |
| 06 Copilot | Verified supported workflow; phase partial | 5 isolated browser tests; desktop/mobile screenshots; real save/replay/settlement/undo/import | Arbitrary mid-hand accounting edits, individual-combination editor, richer range-vs-range/sensitivity views |
| 07 Lab | Verified reproducible smoke lab; phase partial | 300 HU and 120 six-seat hands, seat swaps, seeds, pair-clustered intervals, no integrity/action failures | Strong independent holdouts, formal splits, model promotion process, AIVAT |
| 08 Neural | Experimental partial implementation | Kuhn value training/checkpoint/heldout report; exact classical comparator | Deep CFR, ReBeL, public-belief/subgame research; independent policy improvement |
| 09 Expansion | Mathematics/rules baseline only | Multiway accounting/equity tests; exact ICM and blind schedule tests | Multiway strategic evaluation standard; complete tournament engine and decisions |
| 10 Performance | Verified measured local workloads; phase partial | performance.json P50/P95/P99; separate profile capture; Fast/Deep sample choices | Startup/memory/concurrency characterization; hard deadline scheduler/native optimization if justified |
| 11 Adapter | Verified local mock contract; external blocked | LocalAdapter full sessions; hidden-information invariance; stale/repeated ack tests | External platform permission, supported interface and full recovery transport |
| 12 Release | Verified source-launch baseline; phase partial | make check/e2e; dependency audits; clean installation; user/developer docs | Full advanced-phase acceptance; signed/notarised standalone macOS packaging |

## Quality gates
- **A Mathematical correctness:** passes the defined evaluation, equity and pot accounting tests; broader exhaustive checks remain out of scope.
- **B Game integrity:** zero violations in the defined property and simulation suites; continuous table lifecycle unsupported.
- **C Strategy validity:** small-game CFR validated and Hold'em approximation labels enforced; no no-limit equilibrium validation.
- **D Interface:** important supported inputs and complete-hand workflow pass browser tests; advanced editing gaps remain explicit.
- **E Reliability:** local revision/idempotency/recovery controls tested; real transport and hard real-time guarantees incomplete.
- **F Honesty:** actual reports and unresolved scope retained. No permission, guaranteed profit or research-scale claim is invented.

Reproduction commands and precise verification scope: VALIDATION.md. Numerical evidence: BENCHMARKS.md and artifacts/reports/*.json.
