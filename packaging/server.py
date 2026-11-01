"""Frozen loopback engine: no external runtime, shell, or account required."""

import argparse
import json
import os
import socket
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--ready-file", type=Path, required=True)
    parser.add_argument("--token", required=True)
    args = parser.parse_args()
    args.data_dir.mkdir(parents=True, exist_ok=True)
    os.environ["POKER_DB"] = str(args.data_dir / "poker.db")
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", 0))
    sock.listen(128)
    port = sock.getsockname()[1]
    os.environ["POKER_APP_ORIGIN"] = f"http://127.0.0.1:{port}"
    import uvicorn

    from backend.api.main import app

    args.ready_file.write_text(json.dumps({"port": port, "token": args.token, "pid": os.getpid()}))
    try:
        uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")).run(
            sockets=[sock]
        )
    finally:
        sock.close()
        args.ready_file.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
