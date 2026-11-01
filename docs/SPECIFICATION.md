# PROJECT: POKER INTELLIGENCE PLATFORM
## Codex Master Development Specification — Version 1.0

**Project status:** Approved for development  
**Primary environment:** Apple Silicon Mac  
**Primary game:** No-Limit Texas Hold'em  
**Products:** Autonomous Poker AI + Poker AI Copilot  
**Objective:** Create a reliable, mathematically sophisticated, independently tested poker intelligence system with a shared strategy engine.

---

# 0. AUTONOMY DIRECTIVE — MANDATORY

**STRICT INSTRUCTION: WORK CONTINUOUSLY TOWARD COMPLETING THE ENTIRE APPROVED PROJECT IN ONE END-TO-END DEVELOPMENT RUN; DO NOT STOP AFTER PLANNING, PROTOTYPING OR COMPLETING AN INDIVIDUAL PHASE, DO NOT ASK FOR ROUTINE APPROVALS OR REQUIRE USER BABYSITTING, AND INDEPENDENTLY IMPLEMENT, TEST, DEBUG, IMPROVE, DOCUMENT AND PROCEED TO THE NEXT UNFINISHED TASK UNTIL ALL FEASIBLE ACCEPTANCE CRITERIA ARE VERIFIED OR A GENUINE EXTERNAL BLOCKER, PERMISSION REQUIREMENT OR EXECUTION LIMIT PREVENTS FURTHER PROGRESS.**

### Operating rules

1. Take responsibility for engineering decisions within the approved scope.
2. Do not respond with only a plan. Write and run working software.
3. Proceed from one phase to the next without asking whether to continue.
4. Resolve ordinary bugs, dependency problems, integration problems and failing tests independently.
5. Search relevant documentation and inspect the existing repository before choosing implementations.
6. Prefer proven open-source libraries when they meet requirements, rather than rebuilding validated components unnecessarily.
7. Maintain a persistent project plan, progress ledger, blockers ledger and acceptance-test matrix in the repository.
8. Do not mark a feature complete unless it works and has passed appropriate tests.
9. Make reproducible commits after verified milestones, respecting existing repository and branch protection rules.
10. If context is compacted or a task is resumed, recover the project state from repository documentation and continue the earliest incomplete dependency.
11. If a dependency is blocked, continue independent tasks instead of stopping the entire project.
12. Do not invent test results, benchmarks, mathematical guarantees, permissions or implementation status.
13. Do not unnecessarily ask about colours, directory names, implementation details or other reversible choices. Choose sensible defaults and document them.
14. Do not purchase services, incur paid compute charges, expose repositories publicly, alter account security or deploy to external accounts without authorisation.
15. Autonomous live play and real-time decision assistance are permitted only on environments whose rules explicitly authorise those functions. Build and test a simulator and adapter first; never bypass platform restrictions.

**Do not stop working merely because a message, documentation file or milestone is complete. Continue executing the development plan.**

---

# 1. PRODUCT REQUIREMENTS

Build one shared Poker Intelligence Engine used by two independent interfaces.

## Product A: Autonomous Poker AI

The bot must:

- Receive game-state events from an authorised poker environment.
- Identify cards, players, positions, stacks, blinds, pots and legal actions.
- Maintain the full chronological history of each hand.
- Maintain persistent opponent information when identities are reliably known.
- Calculate ranges, equity, expected value and strategic action frequencies.
- Apply validated GTO or approximate equilibrium strategies.
- Adjust conservatively to observed opponent tendencies.
- Select legal actions and bet sizes within a configurable time budget.
- Handle changing tables, connections and player counts.
- Log all decisions, assumptions, model versions and execution results.
- Fail safely when observations are stale, contradictory or incomplete.
- Never access hidden game information unavailable to the acting player.

## Product B: Poker AI Copilot

Build a professional, easy-to-use manual analysis application using the same engine.

The Copilot must:

- Allow full manual entry and correction of relevant poker information.
- Display an interactive poker table with players and seats.
- Offer a clickable visual card selector.
- Record actions through simple buttons.
- Automatically calculate stacks, contributions and pots wherever possible.
- Estimate opponent ranges without requiring the user to know range theory.
- Provide a 13×13 advanced starting-hand range matrix.
- Display recommended actions, action frequencies and estimated EV.
- Explain the reasoning in understandable language.
- Show mathematical and strategic uncertainty.
- Support full hand replay, saved analysis and what-if scenarios.
- Support both Quick Mode and Advanced Mode.
- Keep technical complexity behind the interface.

The Copilot must not use a weaker strategy engine than the autonomous bot. Equivalent inputs and solver configurations must produce equivalent strategy outputs.

---

# 2. TECHNOLOGY ARCHITECTURE

Recommended initial stack:

**Core:** Python 3.12+ with type checking and deterministic domain models.

**API:** FastAPI, with validated request and response schemas.

**Frontend:** React, TypeScript and Vite, with a carefully designed responsive dark-mode interface.

**Persistence:** SQLite for local sessions, opponent profiles, saved hands and strategy metadata.

**Mathematical research:** NumPy, SciPy, OpenSpiel and other independently validated libraries where suitable.

**Neural learning:** PyTorch, added when necessary for the neural research phases.

**Testing:** pytest, property-based testing, frontend component tests, Playwright end-to-end tests and reproducible benchmarks.

**Performance:** Profile first; use compiled native components only when measured bottlenecks justify them.

**Distribution:** A one-command local development environment, followed by straightforward macOS packaging once functionality is stable.

Before implementation, inspect library versions, licences, platform compatibility and documentation. Pin compatible dependencies.

Design clear module boundaries:

- Game State Engine
- Card and Probability Engine
- Opponent Belief Engine
- Strategic Solver
- Decision Optimiser
- Copilot Application
- Autonomous Game Controller
- Simulation and Evaluation Lab

All modules must use a canonical, versioned game-state schema.

---

# 3. DEVELOPMENT PHASES

## PHASE 00 — Repository and Architecture

Create the project foundation.

Tasks:

- Inspect the working directory and existing projects.
- Avoid modifying unrelated repositories.
- Initialise or configure version control.
- Create a complete architecture document.
- Document assumptions and supported game variants.
- Establish environment setup and dependency management.
- Establish automated tests, linting and type checking.
- Create an issue/risk register.
- Create an acceptance-test register.
- Establish reproducible random seeds.
- Implement structured logging.
- Create an AGENTS.md file containing the autonomy, verification and safety requirements.
- Create a progress ledger identifying completed, active, blocked and unverified tasks.

**Completion:** A working development environment and passing initial build/test pipeline.

## PHASE 01 — Authoritative Poker Rules Engine

Develop or adapt a properly validated poker game-state engine.

Support:

- Standard 52-card No-Limit Texas Hold'em.
- Heads-up through six-handed tables.
- Cash-game rules and configurable blinds, antes and rake.
- Dealer button and blind rotation.
- Position calculation and action order.
- Player joins, leaves, disconnects, seat changes and sit-outs.
- Player identification distinct from seat identification.
- Preflop, flop, turn, river and showdown.
- Checks, calls, folds, bets, raises and all-ins.
- Minimum raises and incomplete all-in raises.
- Reopening and closing betting.
- Short stacks and deep stacks.
- Main pots and side pots.
- Uncalled bet returns.
- Split pots, odd chips and ties.
- Player eliminations and table transitions.
- Folded players with unknown cards.
- Repeated, late or out-of-order game events.
- Hand completion, game reset and next-hand initialisation.

Use integer chip units to avoid floating-point accounting errors.

Implement immutable or equivalently controlled game-state transitions using a chronological event log.

Support undo/correction through validated replay rather than silently corrupting the current state.

**Completion:** All supported legal game transitions work, chip conservation holds, and independent reference comparisons pass.

## PHASE 02 — Exact Mathematics and Probability Engine

Implement:

- Correct poker-hand evaluation.
- Five-card and seven-card hand ranking.
- Exact combination counting.
- Card removal and known dead cards.
- Remaining-deck calculations.
- Preflop, flop, turn and river equity.
- Probability-weighted opponent ranges.
- Exact heads-up equity where computationally practical.
- Multiway equity using compatible joint hand assignments.
- Monte Carlo sampling when exact enumeration is expensive.
- Adaptive sampling and variance-reduction techniques where useful.
- Flushes, straights, draws, blockers and redraws.
- Ties, split-pot equity and equity realisation distinctions.
- Calculation caching and reproducibility.

Never treat an unknown folded card as a known removed card.

Separate raw showdown equity from action expected value.

Provide calculation metadata: method, assumptions, numerical accuracy and estimated uncertainty.

**Completion:** The mathematical engine passes independent reference checks and known analytical examples.

## PHASE 03 — Opponent Modelling and Persistent Memory

Create a Bayesian opponent-belief system.

Track:

- Player identity and seat history.
- Number of observed hands.
- Position-specific starting-hand estimates.
- VPIP and PFR.
- Three-bet and four-bet behaviour.
- Continuation-bet frequencies.
- Fold-to-bet and fold-to-raise behaviour.
- Bet-size distributions.
- Aggression, passivity and showdown observations.
- Historical changes in behaviour.
- Confidence and sample-size information.

Features:

- Unknown-player priors.
- Tight, loose, passive and aggressive presets.
- Manual range editing.
- Automated range inference.
- Action-conditioned Bayesian updates.
- Blocker-aware combination weights.
- Uncertainty-aware exploitation.
- Change-point or drift detection where justified.
- Reset, correction, import and export of opponent observations.

Never turn small samples into unjustified certainty.

**Completion:** Deterministic examples pass range-update tests, and adaptation improves independent benchmarks without unacceptable robustness loss.

## PHASE 04 — CFR and Game-Theoretic Strategy Foundation

Use OpenSpiel or independently verified research tools as reference implementations.

Implement and compare:

- Vanilla CFR.
- CFR+.
- Discounted CFR.
- Sampled CFR where advantageous.
- Regret-matching and average-strategy calculations.
- Strategy checkpoints and reproducible training.
- Best-response and exploitability evaluation where tractable.

Start on Kuhn and Leduc poker and other small solvable environments.

Validate numerical convergence before progressing to larger no-limit game abstractions.

Then develop:

- Heads-up No-Limit Texas Hold'em strategy abstractions.
- Position-specific preflop strategies.
- Postflop range-based strategy representation.
- Configurable bet-size abstractions.
- Blueprint strategies for supported stack depths.
- Strategy lookup and interpolation with explicit approximation limits.

**Completion:** Solver implementations match independent small-game references and produce reproducible, benchmarked no-limit strategies.

Do not label an approximate strategy globally GTO merely because it uses CFR.

## PHASE 05 — Decision and Bet-Sizing Optimiser

Build the decision layer that consumes the game state, beliefs, equity information and strategic policy.

Calculate and compare:

- Check/fold/call EV.
- Bet and raise EV.
- Fold equity.
- Pot odds and implied future outcomes.
- Stack-to-pot ratio.
- Effective stack constraints.
- Bluff-to-value composition.
- Range advantage.
- Nut advantage.
- Blocker effects.
- Position-dependent value.
- Future-street consequences.
- Rake-adjusted profitability.
- Strategically mixed action frequencies.

Evaluate relevant bet sizes rather than choosing from an arbitrary fixed amount without justification.

Always validate legality before returning an action.

Return a structured decision containing action probabilities, evaluated bet sizes, values, uncertainty, assumptions and explanations.

**Completion:** Every supported decision is legal, reproducible when seeded, and traceable to its input state and strategy model.

## PHASE 06 — Full Poker Copilot Interface

Build a complete, visually polished application.

### Quick Mode

- Visual poker table.
- Clickable 52-card deck.
- Player seat management.
- Your hand and community cards.
- Pot and stack display.
- Button, blinds and positions.
- Check/call/fold/bet/raise controls.
- Fast bet-size presets.
- Automatic hand timeline.
- Prominent strategy summary.
- Clear indication of missing information.

### Advanced Mode

- All game-rule parameters.
- Manual stack and contribution adjustments.
- Full action history.
- Known and dead card control.
- Opponent range matrix.
- Weighted combination editing.
- Opponent behavioural profiles.
- Detailed action EV comparison.
- GTO frequency visualisations.
- Bluff and value regions.
- Range-vs-range equity.
- Solver configuration and calculation accuracy.
- Sensitivity and what-if analysis.
- Hand and session import/export.

### User Experience Requirements

The user must not need to manually calculate opponent ranges.

Position, pot, legal actions and stack changes should be automatically derived from recorded events.

Provide a full edit/undo facility.

Display important information first and advanced details only when requested.

Every result must distinguish known facts, estimated probabilities and unavailable information.

Implement empty, loading, error, validation, calculation and completed states.

Provide keyboard shortcuts where useful.

Verify the interface using browser-based end-to-end tests and screenshots.

**Completion:** A user can enter, analyse, revise, save and replay a complete hand without writing code or editing JSON.

## PHASE 07 — Simulation and Backtesting Laboratory

Build a simulation system capable of playing large numbers of complete hands autonomously.

Include a diverse opponent library:

- Random.
- Passive.
- Tight-aggressive.
- Loose-aggressive.
- Bluff-heavy.
- Overfolding.
- Calling-station.
- Aggressive three-bettor.
- Adaptively changing opponent.
- Solver-based reference opponent.
- Previously trained versions of our AI.

Support:

- Seeded card deals.
- Matched and duplicate-hand comparisons.
- Seat swaps.
- Identical opponent populations.
- Train/validation/test separation.
- Independent holdout opponents.
- Net winnings after rake.
- bb/100.
- Confidence intervals.
- Variance and drawdown.
- Legal-action errors.
- Game-state integrity failures.
- Decision latency.
- Strategy model versions.

Use AIVAT-style variance reduction only when its assumptions and required reference information are available.

Build a champion/challenger evaluation process.

Never promote a new model merely because it won a small sample.

**Completion:** Reproducible benchmark reports compare strategies using appropriate uncertainty estimates and independently verified game accounting.

## PHASE 08 — Neural GTO and Reinforcement Learning

Develop functioning research implementations of:

- Deep CFR or an appropriately scoped neural CFR variant.
- Neural counterfactual value approximation.
- Self-play data generation.
- Neural training and evaluation pipelines.
- Model checkpoints.
- Model calibration and generalisation testing.
- Public belief state representation.
- ReBeL-inspired learning and search.
- Neural-guided subgame solving.

Begin with tractable games and small abstractions.

Do not claim full-scale ReBeL replication without successfully implementing, training and validating that scale.

Maintain the strongest validated classical CFR strategy as a baseline.

Use neural methods only where controlled benchmarks show meaningful improvements, or explicitly report their experimental status.

**Completion:** Reproducible neural training and evaluation work on validated research environments, with measured comparisons against the classical foundation.

## PHASE 09 — Multiway and Tournament Expansion

Implement and independently validate strategy behaviour for three to six players.

Address:

- Multiway pot equity.
- Joint opponent range constraints.
- Unequal stacks.
- Multiway betting sequences.
- Side pots and multiple all-ins.
- Changes in eligible opponents.
- Multiway strategy approximations.
- Different effective stacks against different opponents.
- Game-specific rake effects.

Extend the rules and evaluation system to tournaments:

- Blind escalation.
- Antes.
- Eliminations.
- Table balancing.
- Payout structures.
- Bubble situations.
- ICM-based prize-equity evaluation.
- Appropriate tournament-specific decision objectives.

Do not reuse a heads-up solver as a supposedly optimal six-handed solver.

Clearly label strategy support levels for each format.

**Completion:** Rules and calculations pass multiway tests, and each strategy format has its own independent evaluation record.

## PHASE 10 — Real-Time Performance Engineering

Profile the engine using actual decision workloads.

Optimise:

- Hand evaluation.
- Combinatorial calculations.
- Range representation.
- Cached strategies.
- State transitions.
- Solver lookup.
- Search allocation.
- Memory use.
- Startup and model loading.
- Concurrent simulations.
- Decision deadline handling.

Measure P50, P95 and P99 latency on the available hardware.

Implement configurable Fast and Deep Analysis modes.

Prioritise precomputed strategies and bounded search for time-constrained decisions.

Use native compiled components only when their performance advantage justifies additional maintenance complexity.

**Completion:** The implementation satisfies its documented, measured latency requirements for each supported mode.

## PHASE 11 — Authorised Live Adapter

Develop a platform-independent interface for externally supplied game events.

Implement:

- Game-state ingestion.
- Event validation.
- Player and seat identification.
- State reconciliation.
- Decision requests.
- Legal-action validation.
- Action submission.
- Action acknowledgements.
- Timeout handling.
- Connection recovery.
- Duplicate-event protection.
- Logging and session termination.

First create a local simulated website or official mock adapter.

The controller must never silently guess an ambiguous state or execute a stale decision.

Real external integration remains disabled until platform permission and the supported interface are established.

Do not bypass platform anti-bot rules or conceal automation.

**Completion:** The autonomous bot plays full sessions through a simulated or expressly authorised interface, with verified execution integrity.

## PHASE 12 — Final Validation, Packaging and Documentation

Complete:

- Full test suite.
- Regression tests.
- Security and dependency review.
- Mathematical validation report.
- Strategy benchmarking report.
- Performance and profiling report.
- UI end-to-end testing.
- Data persistence and recovery tests.
- Fresh-install verification.
- Working local run commands.
- User documentation.
- Developer architecture documentation.
- Known limitations.
- Model comparison report.
- Remaining research challenges.
- Final acceptance matrix.

Package a straightforward local installation and launch experience for macOS.

Remove broken navigation, dead controls, placeholders and misleading outputs.

Do not represent planned capabilities as implemented features.

**Completion:** A reproducible, documented software system that can be installed, launched, analysed and tested from a clean environment.

---

# 4. REQUIRED PROJECT STRUCTURE

Use a structure comparable to:

poker-intelligence/
- AGENTS.md
- README.md
- pyproject.toml
- Makefile
- backend/
  - game/
  - cards/
  - equity/
  - ranges/
  - opponents/
  - strategy/
  - solvers/
  - neural/
  - decisions/
  - api/
  - persistence/
- frontend/
  - components/
  - pages/
  - table/
  - ranges/
  - charts/
  - state/
- simulator/
  - environments/
  - opponents/
  - experiments/
  - evaluation/
- adapters/
  - simulator/
  - authorised-platform/
- tests/
  - unit/
  - integration/
  - property/
  - reference/
  - adversarial/
  - performance/
  - end-to-end/
- benchmarks/
- configs/
- scripts/
- docs/
  - ARCHITECTURE.md
  - MASTER_PLAN.md
  - PROGRESS.md
  - ACCEPTANCE.md
  - RISKS.md
  - BENCHMARKS.md
  - LIMITATIONS.md
- artifacts/
  - reports/
  - models/
  - reproducibility/

Adapt the structure if there is a compelling implementation reason, but preserve clean module boundaries.

---

# 5. NON-NEGOTIABLE QUALITY GATES

## Gate A — Mathematical correctness

- No accepted duplicate-card state.
- Verified hand evaluation.
- Correct conditional card probabilities.
- Correct split pots and side pots.
- Correct handling of incompatible opponent hands.
- Independent reference checks.

## Gate B — Game integrity

- Zero chip-conservation violations in the defined property-based tests.
- Zero illegal actions in the defined stress-test suite.
- Reproducible event replay.
- Correct heads-up position changes.
- Safe handling of unknown or conflicting states.

## Gate C — Strategy validity

- CFR matches independent small-game benchmarks.
- Exploitability assessed where tractable.
- Hold'em strategy approximations clearly labelled.
- No hidden-information leakage.
- Independent evaluations against diverse opponents.

## Gate D — Interface completeness

- Every important input is editable.
- Correct card selection.
- Persistent hand timeline.
- Opponent profiles and weighted ranges.
- Clear action summaries and explanations.
- No non-functional primary controls.
- Automated end-to-end tests pass.

## Gate E — Operational reliability

- Bounded decision computation.
- Safe fallback for uncertain or incomplete states.
- No duplicate external actions.
- Verified execution acknowledgements.
- Tested interruption and recovery.

## Gate F — Honest completion

- No invented model performance.
- No invented research results.
- No fake test passes.
- No claim that a restricted platform permits bots without evidence.
- No claim of guaranteed profit.
- Remaining risks documented clearly.

---

# 6. AUTONOMOUS IMPLEMENTATION WORKFLOW

At the beginning of the run:

1. Inspect the environment and repository.
2. Create the master plan and acceptance register.
3. Identify independent workstreams.
4. Establish a working build.
5. Start implementation immediately.

During development:

1. Implement a functional capability.
2. Run relevant tests.
3. Inspect failures.
4. Repair defects.
5. Rerun tests.
6. Update acceptance evidence.
7. Commit verified progress.
8. Select the next highest-priority unfinished dependency.
9. Continue.

Use independent parallel work only where it does not create repository conflicts or duplicate responsibility.

Prioritise correctness before performance, and measured improvement before algorithmic complexity.

If resources are constrained, preserve a fully working simpler version and document the limitations of more advanced research components.

If an external blocker prevents a particular feature, document it once and continue every unaffected task.

Do not end the assignment with a list of things the user must manually implement.

---

# 7. DEFINITION OF DONE

The initial integrated product is complete only when:

- A working poker game-state engine exists.
- The engine supports full tested cash-game hands from heads-up through six-handed tables.
- Cards, bets, player changes and game rules are tracked correctly.
- Equity and opponent-range calculations are functional.
- A validated CFR-based strategic baseline is available.
- The decision engine outputs legal, explainable strategic choices.
- The Copilot is visually usable and stores complete hand histories.
- The autonomous agent plays through a complete simulated session.
- Statistical backtesting produces reproducible reports.
- Training and evaluation pipelines run successfully.
- Core acceptance tests pass.
- Fresh installation and startup instructions have been verified.

Advanced neural, tournament, multiway strategic and real-platform capabilities must separately satisfy their own acceptance tests before being labelled complete.

The final report must give:

- What was actually built.
- What was tested.
- Numerical benchmark results.
- Which capabilities remain experimental.
- Which capabilities are blocked and why.
- How to launch the software.
- How to run simulations.
- How to train and compare models.
- How to use the Copilot.
- How to connect a permitted game environment.
- Exact evidence for each completed milestone.

**Final instruction: Deliver the strongest demonstrably correct and tested integrated poker intelligence platform achievable within the available environment and resources. Continue independently through the approved phases, and never substitute claims of completion for working, independently verified software.**