# Poker Intelligence Platform
Approved scope and acceptance criteria: docs/SPECIFICATION.md. Continue IMPLEMENT → TEST → FIX → VERIFY; do not stop at planning or individual milestones. Read CURRENT_STATE.md first on resumption, then only relevant modules/spec sections.

Use integer chips, controlled event replay, versioned schemas, bounded seeded computation, and evidence before completion claims. Never expose hidden cards to decisions. Only local simulation is authorised for automated play; external adapters stay disabled without explicit platform permission. Never claim approximate Hold'em policies are GTO or profitable. Preserve uncertainty and experimental labels.

Run `make check` for integrated milestones; targeted pytest tests during development. Document failures and unsupported features honestly in docs/ACCEPTANCE.md and docs/LIMITATIONS.md. Commit verified milestones. Keep state concise. Do not incur paid services or change unrelated repositories.

Independent frontend and solver work may run in parallel with backend implementation; ownership must be disjoint. Do not revert others' changes.
