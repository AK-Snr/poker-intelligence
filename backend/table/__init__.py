"""Persistent cash-table seating; current hands remain event-sourced and immutable."""

from .store import TableStore

__all__ = ["TableStore"]
