# Architecture
Local-first Python API and React Copilot. Canonical schema v1 describes an observed hand; PokerKit is the authoritative rules implementation. Commands are validated by replaying immutable configuration and chronological events; a failed command cannot mutate stored history. Integer chip units are mandatory. SQLite stores configuration, events, and revisions transactionally. Optimistic revisions protect against stale actions.

The card/equity layer uses Treys for fast evaluation and PokerKit for independent ranking comparisons. Seeded, bounded Monte Carlo and exact river enumeration expose numerical metadata. Opponent ranges are weighted concrete combinations with public blockers; unknown folded cards are never removed. The decision service receives only actor-visible state, never simulator hidden cards. Hold'em policies are explicitly approximate; small-game CFR research is kept separate.

The same decision function serves the Copilot and simulator adapter. The local controller uses revision/actor checks and acknowledgements; no external platform is enabled. Reports store seeds, model identifiers, uncertainty and actual results. Research checkpoints must declare their game and cannot be presented as no-limit equilibrium blueprints.

Frontend and API serve from localhost. No cloud, telemetry, accounts or paid services. Development frontend proxies /api. Production assets are served by FastAPI. The API rejects conflicting cards, stale revisions, unsupported schemas, invalid events and malformed imports. SQLite updates use transactions. Config and imports have strict size bounds.

Cash-table sessions share SQLite with hand histories; next-hand creation and the table pointer commit atomically under revision checks. Active-hand lineup changes are pending intentions, preserving the immutable replay and pots. Tournaments use versioned complete checkpoints with their own chips/prize accounting.

River CFR+ is a separate public-range, one-bet river abstraction with exact best-response diagnostics. Neural experiments run one bounded background job per app, retain status/checkpoints and never auto-promote. The HTTP mock wraps the same local dealer contract and rejects external addresses; its bounded sessions are ephemeral, while durable observed hands/tournaments remain in storage.

The macOS shell starts an embedded frozen server on a random loopback port and uses WKWebView for the desk. Startup validates a per-launch ready token, then health; quit terminates the child. Native JSON save/open panels serve exports/imports. No Python/Node installation is required by the packaged app.
