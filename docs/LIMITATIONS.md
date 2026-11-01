# Support boundaries

The full master specification is NOT complete. This delivery is a tested local research baseline. Do not infer production or strategic completeness from a running interface or from small-game CFR.

## Strategy
- Hold'em decisions use showdown equity, conservative zero fold equity, check-down/all-call EV scenarios and a heuristic softmax mixture. No Hold'em GTO blueprint, depth interpolation, future-street search, equity realisation, implied odds, nut/range advantage optimisation, or validated exploitative response solver is implemented.
- Recorded preflop raises condition broad range priors through heuristic likelihoods. These are not calibrated Bayesian likelihoods. Postflop action-conditioned ranges and benchmark-proven adaptive exploitation remain research work.
- Multiway equity conditions on compatible joint holdings, but side-pot action EV uses shared showdown equity and is approximate. No multiway equilibrium claim.
- Opponent profiles are descriptive hand-counted statistics. Three-/four-bets, continuation bets, full bet-size distributions, drift detection and robust deployment of opponent adaptation remain incomplete. Stable identity is supplied explicitly; names/seats are not reliable identities.
- Kuhn CFR/CFR+/DCFR are fully enumerated research implementations. Leduc uses chance-sampled training and optional exact OpenSpiel evaluation. These games do not solve no-limit Hold'em.
- Neural work is a small NumPy value regressor trained on Kuhn policy data. It is not Deep CFR, ReBeL, neural counterfactual subgame solving or a large-scale self-play system. It does not beat exact classical values.

## Rules and interface
- Tested cash-game hands support two to six occupied seats, integer blinds/antes, rotations between separately configured hands, short all-ins, reopening, side pots, ties, unknown cards and replay corrections.
- No continuous table-management protocol for joins/leaves/disconnects, sit-outs or table balancing exists. Start a new hand configuration to change players, seats or blinds. Simulations reset stacks each hand; elimination/carryover sessions are not implemented.
- Antes use equal per-player antes, not big-blind-ante variants. Rake is no-flop/no-drop, floored to integer chips, with a cap per consolidated settlement pot (PokerKit convention), not a promise of any room's rake rules.
- Opponent showdown cards must be entered for unresolved contested pots. Unknown holdings are never randomly fabricated for observed hands. All-in runouts may pause for card reveal before dealing the board.
- Undo/replay/fork supports corrections; arbitrary mid-hand stack/contribution surgery and arbitrary event reordering are intentionally not accepted. Configuration changes require a new hand/variation from setup.
- The interface edits starting-hand classes with weights. APIs also accept concrete combination weights; a dedicated individual-combination editor and full range-vs-range UI remain incomplete.
- ICM and blind schedules are exact mathematical helpers with tests, not a tournament engine, payout editor, table balancer or validated tournament strategy.

## Evaluation and operations
- Simulator opponents are simple uncalibrated test policies. Reported bb/100 and confidence intervals do not establish real-world profitability. No champion/challenger promotion process, AIVAT or formal train/validation/test opponent league is implemented.
- Performance targets apply to measured local workloads. Deadline checks bound sampled evaluation work; cache expansion/reference enumeration and scheduler delays mean this is not a hard real-time guarantee. A timed-out calculation can return fewer samples with explicit metadata, or fail safely.
- SQLite stores local data without encryption; there is no multiuser authentication. Host/origin guards and loopback binding are appropriate only for a single-user local tool. Do not expose it publicly.
- The `.command` launcher is a source distribution requiring uv/Node and first-install network access. No signed/notarised standalone macOS application, installer or offline wheel bundle exists.
- The externally authorised platform adapter is not implemented. No permission to automate any real poker site is assumed.
