import json
import socket
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request, urlopen

import pytest
import uvicorn
from fastapi import FastAPI

from adapters.http import LocalHTTPClient, TransportError, create_mock_router, play_http_hand
from backend.game.models import Event, HandConfig, Player


def config(n=2):
    return HandConfig(
        players=[Player(id=f"person-{i}", name=f"Seat{i}", stack=40) for i in range(n)],
        button=0,
        hero=0,
        hero_cards=["As", "Kh"],
    )


@contextmanager
def running_mock():
    app = FastAPI()
    app.include_router(create_mock_router())
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(128)
    port = listener.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
    thread = threading.Thread(target=lambda: server.run(sockets=[listener]), daemon=True)
    thread.start()
    for _ in range(500):
        if server.started:
            break
        if not thread.is_alive():
            raise RuntimeError("Local HTTP test server failed to start")
        time.sleep(0.01)
    else:
        raise RuntimeError("Local HTTP test server startup timeout")
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        listener.close()
        assert not thread.is_alive()


@pytest.fixture
def origin():
    with running_mock() as url:
        yield url


def call(client, view, action="check_call", action_id="action-1"):
    return client.submit(
        view["session_id"],
        revision=view["revision"],
        actor=view["actor"],
        event=Event(type="action", action=action),
        action_id=action_id,
    )


def test_real_socket_full_hand_controller_uses_shared_policy_and_acknowledgements(origin):
    client = LocalHTTPClient(origin)
    result = play_http_hand(client, config(), seed=42, samples=100)
    assert result["complete"] and result["final"]["status"] == "complete"
    assert sum(p["stack"] for p in result["final"]["players"]) == 80
    assert result["actions"]
    for action in result["actions"]:
        assert action["model"].startswith("holdem")
        assert action["ack"]["acknowledged"]
        assert action["ack"]["revision"] == action["revision"] + 1
    assert not result["external_play_enabled"]
    assert not {"hero_cards", "known_cards", "config", "events"} & result["final"].keys()
    with pytest.raises(TransportError) as missing:
        client.snapshot(result["session_id"])
    assert missing.value.status == 404


def test_unknown_opponent_deals_do_not_change_actor_observation(origin):
    client = LocalHTTPClient(origin)
    views = [client.create_session(config(), seed) for seed in (1, 2)]
    for view in views:
        assert view["known_cards"] == {str(view["actor"]): ["As", "Kh"]}
        assert view["config"]["hero_cards"] == ["As", "Kh"]
        assert all(e["type"] != "cards" for e in view["events"])
    assert {k: v for k, v in views[0].items() if k not in {"session_id", "seed"}} == {
        k: v for k, v in views[1].items() if k not in {"session_id", "seed"}
    }
    for view in views:
        call(client, view, "fold")
        terminal = client.observation(view["session_id"])
        assert terminal["status"] == "complete"
        assert not {"hero_cards", "known_cards", "config", "events"} & terminal.keys()
        client.delete_session(view["session_id"])


def test_read_only_recovery_board_advance_stale_conflict_and_duplicate_ack(origin):
    client = LocalHTTPClient(origin, retries=3)
    first = client.create_session(config(), 42)
    ack = call(client, first)
    second = client.observation(first["session_id"])
    call(client, second, action_id="action-2")
    pending = client.snapshot(first["session_id"])
    assert pending["needs_board"] == 3 and pending["revision"] == 2
    assert client.snapshot(first["session_id"]) == pending
    dealt = client.observation(first["session_id"])
    assert len(dealt["board"]) == 3 and dealt["revision"] == 3
    assert client.observation(first["session_id"]) == dealt
    assert call(client, first) == ack  # Exact lost-ack retry still works after later revisions.
    with pytest.raises(TransportError) as stale:
        call(client, first, action_id="new-stale-id")
    assert stale.value.status == 409
    with pytest.raises(TransportError) as conflict:
        call(client, first, "fold")
    assert conflict.value.status == 409
    assert client.snapshot(first["session_id"]) == dealt


def test_capacity_and_card_commands_are_bounded(origin):
    client = LocalHTTPClient(origin)
    ids = [client.create_session(config(), seed)["session_id"] for seed in range(32)]
    with pytest.raises(TransportError) as capacity:
        client.create_session(config())
    assert capacity.value.status == 429
    with pytest.raises(ValueError):
        client.submit(
            ids[0],
            revision=0,
            actor=0,
            event=Event(type="board", cards=["2s", "3h", "4d"]),
            action_id="bad",
        )
    for sid in ids:
        client.delete_session(sid)
    assert client.create_session(config())["status"] == "playing"
    with pytest.raises(ValueError):
        create_mock_router(max_sessions=33)


@pytest.mark.parametrize(
    "url",
    [
        "https://127.0.0.1:8000",
        "http://example.com",
        "http://127.1",
        "http://2130706433",
        "http://127.0.0.1.evil.example",
        "http://user@localhost",
        "http://localhost?x=1",
        "http://127.0.0.1/#fragment",
        "http://127.0.0.1/api/mock",
        "http://[::1]:8000",
        "http://localhost:0",
        "http://localhost:65536",
        "http://localhost\\@example.com",
    ],
)
def test_external_or_ambiguous_urls_are_rejected(url):
    with pytest.raises(ValueError):
        LocalHTTPClient(url)


@contextmanager
def unreliable_proxy(target):
    attempts = []
    lost = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.forward()

        def do_POST(self):
            self.forward()

        def do_DELETE(self):
            self.forward()

        def forward(self):
            body = (
                self.rfile.read(int(self.headers.get("Content-Length", "0")))
                if self.command == "POST"
                else None
            )
            request = Request(
                target + self.path,
                data=body,
                method=self.command,
                headers={"Content-Type": "application/json"},
            )
            with urlopen(request, timeout=3) as response:
                payload = response.read()
            if self.path.endswith("/actions"):
                attempts.append(body)
                if not lost:
                    lost.append(True)
                    # Server committed the action, then the wire lost its acknowledgement.
                    self.connection.shutdown(socket.SHUT_RDWR)
                    self.connection.close()
                    return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", attempts
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_actual_disconnect_after_commit_retries_identical_body_and_applies_action_once(origin):
    with unreliable_proxy(origin) as (proxy, attempts):
        client = LocalHTTPClient(proxy, timeout=1, retries=2, backoff=0)
        view = client.create_session(config())
        ack = call(client, view, action_id="retry-exact-command")
        assert ack["revision"] == 1
        assert len(attempts) == 2 and attempts[0] == attempts[1]
        assert json.loads(attempts[0])["action_id"] == "retry-exact-command"
        snapshot = client.snapshot(view["session_id"])
        assert snapshot["revision"] == 1
        assert len(snapshot["events"]) == 1


def test_redirect_is_never_followed():
    reached = []

    class Redirect(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            reached.append(self.path)
            self.send_response(302)
            self.send_header("Location", "http://example.com/unauthorized")
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Redirect)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        client = LocalHTTPClient(f"http://127.0.0.1:{server.server_port}", backoff=0)
        with pytest.raises(TransportError) as redirect:
            client.snapshot("00000000-0000-0000-0000-000000000001")
        assert redirect.value.status == 302
        assert len(reached) == 1
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
