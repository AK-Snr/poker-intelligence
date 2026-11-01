"""Run a real local tournament and save the reproducible complete checkpoint/report."""

import argparse
import json
from pathlib import Path

from backend.tournament import TournamentConfig, TournamentSession


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--players", type=int, choices=range(2, 37), default=12)
    parser.add_argument("--stack", type=int, default=100)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-hands", type=int, default=1000)
    parser.add_argument("--policy", default="random")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--output", type=Path, default=Path("artifacts/reports/tournament.json"))
    args = parser.parse_args()
    if args.resume and args.config:
        parser.error("Choose either --resume or --config")
    if args.resume:
        session = TournamentSession.load(args.resume)
    else:
        config = (
            json.loads(args.config.read_text())
            if args.config
            else {
                "seed": args.seed,
                "players": [
                    {
                        "id": f"local-player-{i + 1}",
                        "name": f"Player {i + 1}",
                        "stack": args.stack,
                        "policy": args.policy,
                    }
                    for i in range(args.players)
                ],
                "payouts": [100, 60, 40][: args.players],
            }
        )
        session = TournamentSession(TournamentConfig.model_validate(config))
    report = session.run(args.max_hands)
    session.save(args.output)
    print(
        json.dumps(
            {
                "output": str(args.output),
                "status": report["status"],
                "completed_hands": report["completed_hands"],
                "winner": report["winner"],
                "live_players": report["live_players"],
                "chips": report["total_chips"],
                "prizes_paid": report["prizes_paid"],
                "prize_pool": report["prize_pool"],
                "label": report["policy_label"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
