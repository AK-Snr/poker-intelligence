# Current state
## DONE
- Working local Copilot, shared approximate decision service and complete simulated-hand controller.
- Two–six-seat observed cash hands: validated replay, integer accounting, side pots, unknown-card pauses, undo/fork/import/export and SQLite recovery.
- Exact river / seeded weighted joint-range equity, bounded cache, conservative confidence intervals and broad preflop range inference.
- Persistent opponent profiles with explicit identities, Beta uncertainty and atomic invalidation on corrections.
- Kuhn CFR/CFR+/DCFR and independently validated Leduc CFR; experimental neural value regression; exact ICM/blind helpers.
- 81 Python tests with optional OpenSpiel oracle; default 80 pass / one optional skip. Five isolated browser tests, lint/types/build pass.
- Independent clean Python3.12 frozen install/tests/build and source launch verified; main development Python3.14.7.
- 300 HU + 120 six-seat simulation hands: zero action/accounting failures. Actual results in artifacts/reports and docs/BENCHMARKS.md.
- Dependency audits: no known vulnerabilities. Local launch running at http://127.0.0.1:8000 with an explicitly labelled example hand.
## IN PROGRESS
- None for the tested local baseline. Entire master specification remains incomplete; see docs/ACCEPTANCE.md.
## NEXT
- Earliest strategic dependency: independently validated heads-up Hold'em abstraction/blueprint and future-street search.
- Strong holdout league, calibrated response models and champion/challenger gates before strategy promotion.
- Continuous table lifecycle, tournament engine, richer profile/combo editing, Deep CFR/ReBeL and standalone signed packaging.
## BLOCKED
- Real-platform adapter requires explicit platform permission and supported interface; external play disabled.
## IMPORTANT DECISIONS
- Hold'em uses showdown-EV heuristics; toy-game CFR does not imply Hold'em GTO or profitability.
- Unknown observed holdings never settle randomly. Rake cap applies per consolidated pot, no-flop/no-drop.
- IDs are distinct from names/seats; variants/imported copies must not count as new real opponent observations.
- Browser tests own ports8001/5174 and isolated DB; default user data is artifacts/poker.db.
- Earlier agent development data preserved in ignored artifacts/development-scratch-*.db; no remote repo/deployment created.
