# Poker Intelligence | Computational game theory & decision science

An offline research laboratory for imperfect-information games, uncertainty-aware decision modelling and reproducible simulation. The research examines how equilibrium algorithms, statistical inference and constrained abstractions behave under explicitly stated assumptions.

## Research at a glance

| Area | Scope |
|---|---|
| Equilibrium research | Counterfactual regret minimisation (CFR), CFR+ and bounded small-game experiments |
| Decision modelling | Weighted-range equity, sampling uncertainty and rule-constrained simulation |
| Empirical evaluation | Seeded benchmarks, independent reference comparisons where documented, and failed challenger tests retained |
| Software | Local Python/FastAPI decision service, React research interface and SQLite persistence |

**Evidence boundaries:** exact or measured small-game results do not imply unrestricted Hold’em equilibrium, real-world profitability or live-platform capability. External platform play is disabled. The default Hold’em recommendations remain disclosed heuristics.

**Review first:** [measured benchmarks](docs/BENCHMARKS.md), [mathematical coverage](docs/MATH_COVERAGE.md), [validation](docs/VALIDATION.md), [limitations](docs/LIMITATIONS.md), [architecture](docs/ARCHITECTURE.md) and [acceptance matrix](docs/ACCEPTANCE.md). These records describe historical validation. A separate [independent archived Kuhn evaluation](docs/PORTFOLIO_RECONCILIATION.md) reproduces the saved policies’ reported exploitability and self-play values; training and full application tests were not rerun.

## Application scope

A local poker study desk and simulation laboratory for Apple Silicon. The React Copilot and autonomous **local simulator** share one decision service. It supports observed two- to six-player no-limit Hold’em hands, weighted-range equity, persistent hand histories, replay, variations and descriptive opponent profiles.

The desk now includes continuous table management, multi-table tournaments, river CFR+ and actual Kuhn Deep CFR experiments. Default recommendations remain disclosed heuristics; the river solver’s equilibrium metric applies only to its one-bet river abstraction. Experimental all-street short-stack CFR, recursive Kuhn belief learning/search and exact constrained Kuhn adaptation are also implemented. Full no-limit equilibrium and full Hold’em ReBeL remain research gaps. External poker-platform play is disabled.

## Launch

On Apple Silicon macOS 14+, the standalone application can be built locally using `./scripts/build_macos.sh`. The generated `build/macos/Poker Intelligence.app` and `build/macos/Poker-Intelligence-arm64.dmg` are not tracked in Git and are not supplied by a fresh clone. If you already have a locally built bundle, it includes its runtime. Native data lives in `~/Library/Application Support/Poker Intelligence`. Local builds are ad-hoc signed; public distribution requires owner-supplied Developer ID signing and notarisation.

For source development:

Prerequisites: [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Node.js](https://nodejs.org/) 22+. Python 3.12–3.14 is supported; uv manages the Python environment. In this folder:

```sh
./scripts/launch.sh
```

Open **http://127.0.0.1:8000**. First launch installs locked dependencies and builds the interface. On macOS you can also double-click **Launch Poker Intelligence.command**. Stop with Control-C. The server binds only to loopback. No account, payment or remote service is needed.

## Use the Copilot

1. Choose **Set up a hand**. Enter two to six occupied seats, stacks in integer chips, blinds, your seat and the dealer button. Advanced mode adds antes, rake and optional stable player IDs.
2. Click **Your hand** and pick two cards. Record each acting player's legal actions; stack, pot and action order update automatically. “Raise to” means the total contribution on the current street, not the additional chips.
3. When betting finishes, select **Deal flop**, then turn and river. All-in hands may require the other player's cards to be revealed before the runout. Missing information pauses analysis or settlement.
4. On your turn choose **Analyse decision**. Quick mode uses 1,000 samples; advanced mode offers sample counts, a 13×13 weighted range editor and known dead cards. Unknown folded cards stay in the deck. Reported uncertainty covers sampling only, not range/model error.
5. Use the timeline to replay, **Undo** to correct an event, or **Fork** to explore a variation. Card corrections reconstruct the hand through validated replay. Export/import transfers the complete configuration and events. Hands save automatically in SQLite.
6. At completion, **Record opponent profiles** only when the supplied stable IDs identify the actual players. Profiles show hand-counted Beta posteriors and credible intervals; repeated recording is idempotent. Undoing a recorded hand invalidates its profile observations. Variations/imported copies should not be recorded as new real observations.

Click a seat or **Manage seats & players** to add, replace, remove or sit out a player. Choose **Left now** to fold them on their actual turn, or **Leave after hand** to finish first. Changes preserve existing pots and all-in rights. **Next hand** carries final stacks, rotates the dealer and clears cards. Pick your seat explicitly if the lineup changes.

Open **Lab** for 2–36-player tournaments, saved checkpoints, payout/level controls and bounded neural training with progress/cancellation. In Advanced mode, select river CFR+ for supported heads-up river spots.

Advanced analysis adds exact current made-hand range/nut comparisons, exact draw-category outcomes and optional future-payoff/realisation scenarios. These diagnostics preserve the distinction between showdown maths, assumptions and strategic guarantees. The all-street checkpoint requires matching heads-up starting stacks/blinds (bundled example:12 chips, blinds1/2, dealer seat1). Unsupported configurations fail explicitly; unseen states disclose a uniform fallback.

Source data is stored at `artifacts/poker.db`; set `POKER_DB` before launch to choose another path. With the server stopped, copy the database for a backup, or export individual hands in the app. Do not copy a live SQLite file without its WAL; use SQLite's backup API for live backups.

## Development and verification

```sh
make setup
make check
make e2e
```

`make check` runs Python lint/format/type checks, tests, TypeScript checks and the production build. `make e2e` starts its own isolated backend and frontend on ports 8001/5174, avoiding user data. Browser tests use local Chrome when available; otherwise install Chromium with `cd frontend && npx playwright install chromium`. Browser tests include actual analysis, complete-hand settlement, replay/undo/import/export, profile recording and mobile layout.

Development servers can run separately:

```sh
uv run --frozen uvicorn backend.api.main:app --host 127.0.0.1 --port 8000 --reload
npm --prefix frontend run dev
```

## Simulate and train

```sh
# 150 paired deals = 300 complete hands; fixed seed, seat swaps
uv run --frozen python -m simulator.evaluation.run --hands 150
uv run --frozen python -m simulator.evaluation.run --hands 60 --players 6 --output artifacts/reports/simulation-six-handed.json

# Kuhn CFR / CFR+ / discounted CFR and experimental neural value regression
uv run --frozen python -m scripts.train --iterations 10000

# Seeded Leduc chance-sampled CFR
uv run --frozen python -m scripts.train_leduc --iterations 100000

# Local measured Fast/Deep workloads and separate profiler capture
uv run --frozen python -m scripts.profile --repetitions 30
```

Reports are written to `artifacts/reports/`; checkpoints go to `artifacts/models/`. Kuhn exploitability is computed exactly in-process. Leduc's optional independent oracle uses OpenSpiel; see [validation](docs/VALIDATION.md). Without that oracle, Leduc reports leave exploitability unavailable rather than inventing it. Deep CFR and public-belief models are experimental and are not promoted over the stronger classical baseline. Advanced commands: `python -m scripts.train_river`, `python -m scripts.train_deep_cfr`, `python -m scripts.train_holdem`, `python -m scripts.train_recursive`, `python -m scripts.evaluate_adaptive`, and `python -m scripts.simulate_tournament` (use the project environment; `--help` lists bounded options).

Run an actual local HTTP simulated hand with `uv run --frozen python -m scripts.run_http_bot --players 6` while the app source server is running. The transport validates loopback addresses and preserves action identities across retry/acknowledgement.

To connect another **permitted local environment**, implement the observation/submit/acknowledgement contract in `adapters/simulator/local.py`. Observations contain only the actor’s known cards and public events. Revision and actor checks reject stale actions; repeated action IDs acknowledge the same action once. Real-platform integration remains disabled until explicit permission and a supported interface are established.

See [mathematics and strategy coverage](docs/MATH_COVERAGE.md), [acceptance status](docs/ACCEPTANCE.md), [measured results](docs/BENCHMARKS.md), [limitations](docs/LIMITATIONS.md), [architecture](docs/ARCHITECTURE.md) and [original specification](docs/SPECIFICATION.md).
