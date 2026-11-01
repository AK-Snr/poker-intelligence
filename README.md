# Poker Intelligence

A local poker study desk and simulation laboratory for Apple Silicon. The React Copilot and autonomous **local simulator** share one decision service. It supports observed two- to six-player no-limit Hold’em hands, weighted-range equity, persistent hand histories, replay, variations and descriptive opponent profiles.

**This is a working research baseline, not completion of the entire master specification.** Hold’em recommendations use a disclosed showdown-EV heuristic, not an equilibrium solver. The independently tested Kuhn and Leduc CFR models are separate small-game research models. No external poker platform is connected or enabled.

## Launch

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

Data is stored at `artifacts/poker.db`; set `POKER_DB` before launch to choose another path. With the server stopped, copy the database for a backup, or export individual hands in the app. Do not copy a live SQLite file without its WAL; use SQLite's backup API for live backups.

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

Reports are written to `artifacts/reports/`; checkpoints go to `artifacts/models/`. Kuhn exploitability is computed exactly in-process. Leduc's optional independent oracle uses OpenSpiel; see [validation](docs/VALIDATION.md). Without that oracle, Leduc reports leave exploitability unavailable rather than inventing it. The neural regressor is experimental and is not promoted over the exact classical baseline.

To connect another **permitted local environment**, implement the observation/submit/acknowledgement contract in `adapters/simulator/local.py`. Observations contain only the actor’s known cards and public events. Revision and actor checks reject stale actions; repeated action IDs acknowledge the same action once. Real-platform integration remains disabled until explicit permission and a supported interface are established.

See [acceptance status](docs/ACCEPTANCE.md), [measured results](docs/BENCHMARKS.md), [limitations](docs/LIMITATIONS.md), [architecture](docs/ARCHITECTURE.md) and [original specification](docs/SPECIFICATION.md).
