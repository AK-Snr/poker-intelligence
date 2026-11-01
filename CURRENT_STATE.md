# Current state
## DONE
- Version0.2: continuous Copilot table management, atomic next hand, stable identities, absent-player folds preserving all-in rights.
- River CFR+ concrete public ranges, exact abstraction best response, LP reference and resumable checkpoint.
- Actual Kuhn Deep CFR, independent OpenSpiel policy checks, fixed-policy neural public-belief search with heldout/OOD reports.
- Multi-table tournaments2–36 entrants, chip/level/ante carry, balancing, prizes/ties, scoped ICM objective and checkpoint recovery.
- Lab tournament controls, actual bounded neural jobs/progress/cancel/resume; Advanced river solver.
- Local HTTP mock/controller:19 real-socket tests; frozen six-seat hand completed13 actions. External URLs/redirects rejected.
- Standalone SwiftUI/WKWebView Apple Silicon app and47MB DMG: bundled runtime/reports/icon, native import/export, startup/retry, clean child shutdown verified.
- Final make check:188 tests with independent OpenSpiel; Ruff/mypy60 modules/TypeScript/build pass. Nine browser tests pass. Python/npm audits0 known vulnerabilities.
- Native app creation/export/import/quit verified; codesign and DMG checksum verified. Evidence artifacts/reports/release-0.2.json.
- Source app restarted with current code at127.0.0.1:8000; original artifacts/poker.db preserved.
## IN PROGRESS
- None in the delivered0.2 supported scope. Full master research scope remains incomplete as listed below.
## NEXT
- Use docs/MATH_COVERAGE.md as the precise implemented/partial/missing mathematical and strategy checklist.
- Full preflop/future-street/stack-depth Hold’em solving, calibrated opponent inference/adaptation, complete decision features and strong independent strategy validation remain research work.
- Full ReBeL/safe subgame solving and formal champion/challenger holdout programme remain open; do not label existing scoped models equivalent.
## BLOCKED
- Public notarised macOS distribution needs owner’s Developer ID Application certificate and notarytool keychain profile; scripts/notarize_macos.sh resumes signing. Only Apple Development identity installed.
- Real-platform play needs written platform permission and supported interface; disabled. Local mock sessions are ephemeral, not process-restart durable.
## IMPORTANT DECISIONS
- River guarantee applies only to zero-rake heads-up one-bet fold/call abstraction. Default Hold’em model is heuristic.
- Deep CFR is genuine Kuhn; belief search evaluates fixed policies, not full ReBeL. Classical stronger model retained.
- Seat changes queue for next hand; explicit Left now folds only on actual turn; stacks/identity/pots remain validated.
- Source data artifacts/poker.db; native data ~/Library/Application Support/Poker Intelligence. Browser tests use isolated8001/5174.
- Build outputs ignored: build/macos/Poker Intelligence.app and Poker-Intelligence-arm64.dmg. Rebuild scripts/build_macos.sh.
