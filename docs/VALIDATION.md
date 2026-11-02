# Validation and reproduction

Checks performed on Apple Silicon macOS with Python 3.14.7 and Node 22.23.1. An independent clean directory installed the frozen environment on Python 3.12.14 and built the frontend from `npm ci`.

## Integrated checks
- `make check`: Ruff checks/formatting, mypy (71 source modules), TypeScript and production build, and the Python tests.
- `PYTHONPATH=/tmp/probbot-open-spiel-reference make check`: all **235 Python tests pass**, including the independent Leduc and Deep CFR oracles.
- `make e2e`: **11 real browser tests pass** using isolated backend8001/frontend5174. Tests cover create/card selection/analysis/ranges/action recording/replay/fork/export; unknown showdown reveal/full all-in runout/settlement/undo/import/profile recording; mobile/Escape focus; six-seat mobile overflow; advanced ante/rake/stable identities. Browser page-error assertions are enabled. Advanced flows additionally cover leaving now, adding a player/next-hand stack carry, real tournament completion/export and actual neural job completion.
- Clean Python 3.12 environment: **80 pass, 1 optional skip**, then successful frontend production build.
- One upstream Starlette deprecation warning concerns its current HTTPX-based test client. It does not affect runtime or test results; it is not hidden by warning filters.

## Mathematical checks
`tests/reference/test_cards.py` compares 1,000 seeded random pairs of five-/six-/seven-card hands against both PokerKit and a separate combinatorial reference evaluator. Tests include wheel straights and royal flushes. This is a defined reference sample, not an exhaustive evaluation of every seven-card hand.

`tests/unit/test_equity.py` checks exact river ties/nuts, blockers, card counts, seeded AA-vs-KK equity, multiway ties, impossible joint ranges, invalid states and cache isolation. Weighted Monte Carlo rejects whole conflicting joint assignments, avoiding biased sequential renormalisation. Bounded-share Hoeffding intervals avoid a zero-width certainty claim when an empirical sample variance is zero. Deadline-truncated results use a time-uniform bound and disclose non-convergence.

`tests/property/test_accounting.py` generates 60 seeded-structure Hypothesis examples across two to six players and raked/unraked unequal-stack all-ins. A separate pot-tier allocator and independent hand ranks check payouts, odd chips and conservation. Rules tests additionally cover heads-up button rotation, short raises/reopening, invalid order, unknown showdown pause, and uncalled returns. This is not exhaustive coverage of all table-management rules.

Kuhn value tests compare the known first-player equilibrium value −1/18 and exact information-set-consistent best responses. Checkpoint resumption is reproducible. Leduc is independently compared with OpenSpiel 2.0.2 over all 120 ordered physical deals, 4,320 decision states and 5,880 terminal states. Its actions, actors, chance probabilities and terminal utilities match. Exact strategy exploitability is obtained through OpenSpiel, not inferred from winnings.

## Optional independent Leduc oracle

OpenSpiel is intentionally excluded from normal runtime dependencies. Install the tested version into a separate environment/target compatible with the active Python, then expose that target through `PYTHONPATH`:

```sh
uv pip install --python .venv/bin/python --target /tmp/poker-open-spiel open_spiel==2.0.2
PYTHONPATH=/tmp/poker-open-spiel uv run --frozen python -m pytest tests/reference/test_leduc.py -q
PYTHONPATH=/tmp/poker-open-spiel uv run --frozen python -m scripts.train_leduc --iterations 100000 --open-spiel-reference
```

An installation target is never an input strategy; only the optional oracle imports it. Production analysis and local simulation do not require it. Without the oracle, the CLI explicitly leaves exact Leduc exploitability unavailable. The committed `artifacts/reports/leduc.json` contains the actual independently validated 100k-iteration run.

## Reliability and security
Adversarial tests prove observations remain invariant when only an opponent's hidden cards change, duplicate acknowledgements execute once, stale actions fail, concurrent revision writes commit once, and invalid events leave persisted history untouched. Recovery tests reopen SQLite through a new application instance. Profile invalidation commits atomically with hand correction; the single-process API serialises profile projection and hand edits.

Loopback host/origin guards, strict chip/card schemas, a 256 KiB body cap, parameterised SQL, bounded event/range sizes and bounded caches are exercised. Python and frontend dependency scans report no known vulnerabilities for their audited versions. This is a focused local review, not a claim of complete security assurance or public deployment readiness.

See the machine-readable reports, screenshot evidence and documented unsupported scope in `artifacts/reports/` and `docs/LIMITATIONS.md`.

## Advanced checks
River tests compare exact best responses against a separate normal-form linear-programming oracle, cover illegal/dead card combinations, conditional decision probabilities and deterministic resumed checkpoints. Deep CFR tests independently compare policy values and exploitability with OpenSpiel; weighted reservoirs and exact resumed training are tested. Public-belief tests cover held-out and out-of-distribution prediction and exact depth termination.

Tournament tests check completion, 36 entrants, table balancing, levels/antes, odd/tied prizes, chip conservation, malformed checkpoints and restart recovery. Cash-table tests cover queued replacements/returns, preserved all-in eligibility, concurrent next-hand requests, atomic rollback, physical seats and explicit hero requirements.

The standalone build includes a frozen Python engine, static interface and research reports. Swift compilation, ad-hoc signature verification and frozen loopback smoke tests are performed on Apple Silicon. Public signing/notarisation remains blocked on owner credentials; no signed distribution claim is made.

The HTTP transport adds 19 actual-socket checks: dropped acknowledgements, exact retry identity, stale/conflicting revisions, hidden-card invariance, readonly recovery, terminal privacy, bounded capacity and redirect/external-host refusal. The packaged engine completed a real six-seat HTTP hand in 13 actions. Native creation/export/import and child shutdown were verified through the actual app. DMG checksum and ad-hoc signature verification passed.

## Strategy expansion0.3
All-street external-sampling CFR tests check all-in/runout settlement against an independent rank evaluator, legal finite bet abstraction, information invariance, exact one-big-blind regret updates, deterministic resume, budget abort atomicity and configuration rejection.

Recursive belief tests check full-tree Kuhn convergence, private conditional values, zero-sum neural projection, checkpoint repeatability and recursive execution composition. An earlier evaluation that treated cutoff entries as uniform was corrected; the committed report re-solves descendants under updated public beliefs. Neural performance remains below classical.

Adaptive response tests verify exact worst-case constraints, separate heldout gains and realization-equivalent mixture value linearity. The generic joint Bayesian filter tests explicit action likelihoods, public-card evidence, private conditioning, card compatibility, impossible-evidence rollback and canonical holdings.

New browser checks cover the exact draw/range diagnostics, explicit future-payoff assumptions and experimental all-street checkpoint with unavailable EV labelled instead of invented.

The model-promotion gate uses bounded empirical-Bernstein intervals with Bonferroni allocation over both tails and three frozen opponent populations. The game/seed/populations/criterion are hashed before evaluation, checkpoints are fingerprinted, seat swaps are grouped within each independent deal, and failed/uncertain results cannot modify the production model. A real 1,000-iteration challenger failed the recorded 256-paired-deal comparison.
