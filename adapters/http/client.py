"""Loopback-only urllib transport with bounded, identity-preserving action retries."""

import json
import socket
import time
from http.client import HTTPException
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import UUID, uuid4

from backend.decisions.policy import decide
from backend.game.models import AnalysisRequest, Event, HandConfig


class TransportError(RuntimeError):
    def __init__(self, message: str, *, status: int | None = None):
        super().__init__(message)
        self.status = status


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise TransportError(
            "HTTP redirects are disabled for local simulator transport", status=code
        )


def validate_loopback_url(url: str) -> str:
    """Allow only literal HTTP loopback names; no external host, credentials or query."""
    parsed = urlsplit(url)
    if (
        parsed.scheme != "http"
        or parsed.hostname not in {"127.0.0.1", "localhost"}
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or parsed.path not in {"", "/"}
        or any(char in url for char in ("\\", "\n", "\r", "\t", " "))
    ):
        raise ValueError(
            "Only an HTTP 127.0.0.1 or localhost origin is authorized; external platforms require permission"
        )
    try:
        port = parsed.port
    except ValueError as error:
        raise ValueError("Invalid local HTTP port") from error
    if port is not None and not 1 <= port <= 65535:
        raise ValueError("Invalid local HTTP port")
    # Resolve localhost locally and reject a non-loopback hosts-file mapping.
    if parsed.hostname == "localhost":
        addresses = socket.getaddrinfo("localhost", port or 80, type=socket.SOCK_STREAM)
        if not addresses or any(a[4][0] not in {"127.0.0.1", "::1"} for a in addresses):
            raise ValueError("localhost must resolve only to loopback addresses")
    return f"http://{parsed.hostname}:{port or 80}"


class LocalHTTPClient:
    def __init__(
        self,
        origin: str = "http://127.0.0.1:8000",
        *,
        timeout: float = 5,
        retries: int = 2,
        backoff: float = 0.05,
    ):
        self.origin = validate_loopback_url(origin)
        if (
            not 0.05 <= timeout <= 30
            or type(retries) is not int
            or not 0 <= retries <= 3
            or not 0 <= backoff <= 1
        ):
            raise ValueError("Use timeout0.05..30s, retries0..3 and backoff0..1s")
        self.timeout, self.retries, self.backoff = timeout, retries, backoff
        # Ignore environment proxies; never redirect even to another loopback origin.
        self.opener = build_opener(ProxyHandler({}), NoRedirects())

    def _request(self, method: str, path: str, body=None, *, retry_safe=False):
        payload = (
            json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
            if body is not None
            else None
        )
        attempts = self.retries + 1 if retry_safe else 1
        for attempt in range(attempts):
            try:
                request = Request(
                    self.origin + "/api/mock" + path,
                    data=payload,
                    method=method,
                    headers={"Content-Type": "application/json", "Accept": "application/json"},
                )
                with self.opener.open(request, timeout=self.timeout) as response:
                    raw = response.read(2 * 1024 * 1024 + 1)
                    if len(raw) > 2 * 1024 * 1024:
                        raise TransportError("Local simulator response exceeded size bound")
                    expected = response.headers.get("Content-Length")
                    if expected is not None and len(raw) != int(expected):
                        raise ConnectionError("Incomplete local simulator response")
                    return json.loads(raw)
            except HTTPError as error:
                detail = error.read(8192).decode("utf-8", errors="replace")
                transient = error.code in {502, 503, 504}
                if not transient or attempt == attempts - 1:
                    raise TransportError(detail or error.reason, status=error.code) from error
            except (URLError, TimeoutError, ConnectionError, OSError, HTTPException) as error:
                if attempt == attempts - 1:
                    raise TransportError(f"Local simulator connection failed: {error}") from error
            except (ValueError, UnicodeError) as error:
                raise TransportError("Local simulator returned invalid JSON") from error
            time.sleep(self.backoff * 2**attempt)
        raise TransportError("Local simulator request exhausted retries")

    @staticmethod
    def _session(session_id: str):
        return str(UUID(session_id))

    def create_session(self, config: HandConfig | dict, seed: int = 42):
        cfg = HandConfig.model_validate(config)
        if type(seed) is not int or not 0 <= seed <= 2**32 - 1:
            raise ValueError("Seed must be a nonnegative32-bit integer")
        # Creation is deliberately not retried: no server-assigned session ID yet.
        return self._request("POST", "/sessions", {"config": cfg.model_dump(), "seed": seed})

    def observation(self, session_id: str):
        return self._request(
            "GET", f"/sessions/{self._session(session_id)}/observation", retry_safe=True
        )

    def snapshot(self, session_id: str):
        return self._request("GET", f"/sessions/{self._session(session_id)}", retry_safe=True)

    def submit(
        self, session_id: str, *, revision: int, actor: int, event: Event | dict, action_id: str
    ):
        from adapters.http.mock import SubmitAction

        command = SubmitAction(
            revision=revision, actor=actor, event=Event.model_validate(event), action_id=action_id
        )
        return self._request(
            "POST",
            f"/sessions/{self._session(session_id)}/actions",
            command.model_dump(),
            retry_safe=True,
        )

    def delete_session(self, session_id: str):
        return self._request("DELETE", f"/sessions/{self._session(session_id)}")


def play_http_hand(
    client: LocalHTTPClient, config: HandConfig | dict, *, seed=42, samples=100, max_actions=200
) -> dict:
    """Controller uses only HTTP observations and the shared production decision service."""
    if type(max_actions) is not int or not 1 <= max_actions <= 500:
        raise ValueError("Action budget must be1..500")
    if type(samples) is not int or not 100 <= samples <= 10000:
        raise ValueError("Samples must be100..10000")
    created = client.create_session(config, seed)
    session_id = created["session_id"]
    log: list[dict[str, Any]] = []
    try:
        for turn in range(max_actions + 1):
            view = client.observation(session_id)
            if view["status"] == "complete":
                return {
                    "schema_version": 1,
                    "transport": "local-http-simulator",
                    "seed": seed,
                    "external_play_enabled": False,
                    "session_id": session_id,
                    "actions": log,
                    "final": view,
                    "complete": True,
                }
            if turn == max_actions:
                raise TransportError("HTTP controller reached its bounded action limit")
            actor = view["actor"]
            if actor is None or set(view["known_cards"]) != {str(actor)}:
                raise TransportError("HTTP observation violated the actor-only card boundary")
            decision = decide(
                view,
                AnalysisRequest(
                    revision=view["revision"], seed=(seed + turn) % 2**32, samples=samples
                ),
            )
            event = Event(
                type="action",
                action=decision["action"],
                amount=decision["amount"] if decision["action"] == "raise" else None,
            )
            action_id = str(uuid4())
            ack = client.submit(
                session_id,
                revision=view["revision"],
                actor=actor,
                event=Event.model_validate(event),
                action_id=action_id,
            )
            if (
                not ack.get("acknowledged")
                or ack.get("action_id") != action_id
                or ack.get("revision") != view["revision"] + 1
            ):
                raise TransportError(
                    "HTTP action acknowledgement did not match the submitted command"
                )
            log.append(
                {
                    "actor": actor,
                    "model": decision["model"],
                    "seed": (seed + turn) % 2**32,
                    "revision": view["revision"],
                    "event": event.model_dump(),
                    "ack": ack,
                    "approximate": True,
                }
            )
    finally:
        try:
            client.delete_session(session_id)
        except TransportError:
            pass
    raise TransportError("HTTP hand did not complete")
