# Support boundaries

This delivery supports local study, continuous cash tables, tournaments and bounded solver research. Strategic guarantees apply only to the explicitly tested game abstractions; the master specification’s unrestricted no-limit Hold’em and full ReBeL research goals remain open.

## Strategy
- Default Hold’em decisions use showdown-equity heuristics. Advanced river CFR+ solves a zero-rake heads-up public-range abstraction with one bet and fold/call responses, reporting exact best-response exploitability within that abstraction. Re-raises, future streets, stack-depth interpolation and unrestricted Hold’em equilibrium remain unsupported.
- Recorded preflop raises condition broad range priors through heuristic likelihoods. These are not calibrated Bayesian likelihoods. Postflop action-conditioned ranges and benchmark-proven adaptive exploitation remain research work.
- Multiway equity conditions on compatible joint holdings, but side-pot action EV uses shared showdown equity and is approximate. No multiway equilibrium claim.
- Opponent profiles are descriptive hand-counted statistics. Three-/four-bets, continuation bets, full bet-size distributions, drift detection and robust deployment of opponent adaptation remain incomplete. Stable identity is supplied explicitly; names/seats are not reliable identities.
- Kuhn CFR/CFR+/DCFR are fully enumerated research implementations. Leduc uses chance-sampled training and optional exact OpenSpiel evaluation. These games do not solve no-limit Hold'em.
- Genuine external-sampling Deep CFR trains on Kuhn with replay reservoirs, average-policy learning and resumable checkpoints. Neural public-belief search evaluates fixed policies with held-out/OOD checks; it is not full ReBeL or safe subgame re-solving. Models remain experimental and are not promoted over stronger classical baselines.

## Rules and interface
- Tested cash-game hands support two to six occupied seats, integer blinds/antes, rotations between separately configured hands, short all-ins, reopening, side pots, ties, unknown cards and replay corrections.
- Continuous cash tables preserve physical seats, identity, ending stacks and dealer position. Joins, replacements, departures and sit-outs apply at the next hand; explicit “Left now” folds when that player actually acts, preserving all-in eligibility. Arbitrary live accounting edits remain unsupported. Cash smoke simulations still reset stacks; tournament sessions carry stacks and eliminate players.
- Antes use equal per-player antes, not big-blind-ante variants. Rake is no-flop/no-drop, floored to integer chips, with a cap per consolidated settlement pot (PokerKit convention), not a promise of any room's rake rules.
- Opponent showdown cards must be entered for unresolved contested pots. Unknown holdings are never randomly fabricated for observed hands. All-in runouts may pause for card reveal before dealing the board.
- Undo/replay/fork supports corrections; arbitrary mid-hand stack/contribution surgery and arbitrary event reordering are intentionally not accepted. Configuration changes require a new hand/variation from setup.
- The interface edits starting-hand classes with weights. APIs also accept concrete combination weights; a dedicated individual-combination editor and full range-vs-range UI remain incomplete.
- Tournaments support 2–36 entrants, table balancing, blind/ante levels, elimination, tied finishes, prize allocation and checkpoint recovery. ICM is exact up to nine players and sampled with uncertainty above nine. The optional ICM policy uses a scoped heads-up call/fold objective; no validated full tournament equilibrium strategy is claimed.

## Evaluation and operations
- Simulator opponents are simple uncalibrated test policies. Reported bb/100 and confidence intervals do not establish real-world profitability. No champion/challenger promotion process, AIVAT or formal train/validation/test opponent league is implemented.
- Performance targets apply to measured local workloads. Deadline checks bound sampled evaluation work; cache expansion/reference enumeration and scheduler delays mean this is not a hard real-time guarantee. A timed-out calculation can return fewer samples with explicit metadata, or fail safely.
- SQLite stores local data without encryption; there is no multiuser authentication. Host/origin guards and loopback binding are appropriate only for a single-user local tool. Do not expose it publicly.
- A standalone Apple Silicon macOS 14+ app and DMG bundle the engine and interface without runtime Python/Node installation. The local build is ad-hoc signed. Developer ID signing and Apple notarisation require the owner’s distribution certificate and notarytool credentials. Other architectures/platforms are not packaged.
- The loopback HTTP mock adapter supports real socket transport, revisions, retries and acknowledgements. Its bounded simulated sessions are in memory and do not survive process restart; recovery snapshots handle connection loss within a running server. Real poker-platform integration remains disabled: written platform permission and a supported interface are required.
