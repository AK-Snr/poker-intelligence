# Current state
## DONE
- Version0.3: Copilot cash-table lifecycle, tournaments, local HTTP bot, standalone macOS app from0.2 retained.
- All-street short-stack heads-up external-sampling CFR, legal bet/card abstraction, full runouts, deterministic checkpoints and strict compatible-config API lookup.
- Bundled experimental checkpoint:100 iterations,200 complete traversals,0 aborts,2693 infosets. Unseen states use explicit uniform fallback; conditional EV/exploitability unavailable rather than invented.
- Extended opportunity-counted3bet/4bet/flop-cbet/fold-to-raise/call/aggression/showdown, position stats and bet-size distributions; correction/idempotency and legacy records preserved.
- Exact joint Bayesian range filter with declared action likelihoods, card removal, public updates, private conditioning and impossible-evidence rollback.
- Exact current made-hand range/nut diagnostics, complete flop/turn draw-category enumeration, effective-stack/SPR and explicit future-payoff/realisation sensitivity in Advanced UI.
- Recursive Kuhn public-belief self-play, private-value training and strategy search. Evaluation composes actual descendant re-solving, not uniform cutoff entries. Corrected heldout neural exploitability0.11343 vsclassical0.0002403; not promoted.
- Exact constrained Bayesian adaptive Kuhn response, realization-equivalent mixing and separate scripted holdouts: gains0.19163–0.19960 ante chips/hand; worst-case deterioration<=0.1 vsbaseline. No Hold’em transfer claim.
- Frozen paired Hold’em promotion protocol:1000-iteration challenger/256 new deal groups/3 opponents, two-sided Bonferroni empirical-Bernstein bounds; gate fails, bundled model unchanged.
- Strict full_gto request rejects all uncertified Hold’em engines. Every decision response declares scoped guarantee; no silent substitution.
- Final make check:235 Python tests with independent OpenSpiel;71 modules mypy/Ruff/TS/build pass.11 browser tests pass; new flows/screenshots inspected.
- Updated standalone0.3 app/DMG: frozen checkpoint/reports/UI/strict-GTO rejection verified with PATH=/usr/bin:/bin and empty PYTHONPATH. Signature and DMG checks pass.
- Evidence artifacts/reports/release-0.3.json; source app at127.0.0.1:8000, original DB preserved.
## IN PROGRESS
- Full requested research scope remains incomplete; no full Hold’em GTO certificate exists.
## NEXT
- docs/MATH_COVERAGE.md is the precise implemented/partial/missing checklist.
- Unrestricted Hold’em equilibrium, calibrated learned Hold’em action likelihoods/drift, validated adaptive Hold’em strength, safe neural subgame solving/full Hold’em ReBeL, stack interpolation and stronger independent leagues remain open.
- General adaptive precision, earlier-street exhaustive equity and AIVAT remain unsupported.
## BLOCKED
- Notarised public distribution needs owner’s Developer ID Application certificate and notarytool profile; scripts/notarize_macos.sh resumes signing. Local build ad-hoc signed.
- External-platform play needs explicit platform permission and supported interface; disabled.
## IMPORTANT DECISIONS
- Never equate all-street coverage, neural training, positive small-game gains or passing tests with global GTO.
- River exact best-response metric applies only to zero-rake one-bet HU abstraction. Default Hold’em remains a disclosed heuristic.
- Neural and sampled models remain experimental when heldout/certification gates fail. No automated model promotion on small samples.
- Source data artifacts/poker.db; native data ~/Library/Application Support/Poker Intelligence. E2E isolated8001/5174.
- Build outputs ignored at build/macos/Poker Intelligence.app and Poker-Intelligence-arm64.dmg. Rebuild scripts/build_macos.sh.
