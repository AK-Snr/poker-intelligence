"""Play a complete local simulated hand through the actual loopback HTTP interface."""

import argparse
import json
from pathlib import Path

from adapters.http import LocalHTTPClient, play_http_hand
from backend.game.models import HandConfig, Player


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", default="http://127.0.0.1:8000")
    parser.add_argument("--players", type=int, choices=range(2, 7), default=2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--samples", type=int, default=100)
    parser.add_argument("--output", type=Path, default=Path("artifacts/reports/http-bot.json"))
    args = parser.parse_args()
    config = HandConfig(
        players=[
            Player(id=f"http-local-{i}", name=f"Local seat{i + 1}") for i in range(args.players)
        ]
    )
    report = play_http_hand(
        LocalHTTPClient(args.origin), config, seed=args.seed, samples=args.samples
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(
        json.dumps(
            {
                "output": str(args.output),
                "seed": args.seed,
                "complete": report["complete"],
                "actions": len(report["actions"]),
                "stacks": report["final"]["players"],
                "transport": report["transport"],
                "external_play_enabled": False,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
