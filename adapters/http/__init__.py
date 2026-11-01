"""Operational local simulator HTTP bridge; external real-site play is disabled."""

from adapters.http.client import (
    LocalHTTPClient,
    TransportError,
    play_http_hand,
    validate_loopback_url,
)
from adapters.http.mock import create_mock_router

__all__ = [
    "LocalHTTPClient",
    "TransportError",
    "create_mock_router",
    "play_http_hand",
    "validate_loopback_url",
]
