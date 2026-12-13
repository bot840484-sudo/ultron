"""Persistent storage for conversation history, seen messages, and runtime state.

All data is stored as JSON files under the ``data_dir`` configured in
:class:`Settings`.  The store is intentionally simple - flat files with
no database dependency - so that the bot can run on Railway's tiny
container without external services.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .config import Settings, ConfigError


# ---------------------------------------------------------------------------
# Path helpers
# ---------------------------------------------------------------------------

def _data_dir(settings: Settings) -> Path:
    """Return the absolute path to the bot's data directory."""
    return Path(settings.data_dir).resolve()


def _history_path(settings: Settings) -> Path:
    """Path to the conversation history JSON file."""
    return _data_dir(settings) / "history.json"


def _seen_path(settings: Settings) -> Path:
    """Path to the seen‑messages (anti‑flood) JSON file."""
    return _data_dir(settings) / "seen_messages.json"


def _state_path(settings: Settings) -> Path:
    """Path to the runtime state JSON file."""
    return _data_dir(settings) / "runtime_state.json"


def _ensure_data_dir(settings: Settings) -> None:
    """Create the data directory if it does not exist."""
    Path(settings.data_dir).mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# HistoryStore – manages the conversation history
# ---------------------------------------------------------------------------

class HistoryStore:
    """Persistent conversation history indexed by chat_id.

    Each entry is a dict with at least:
    - ``"role"``: "user" | "assistant" | "system"
    - ``"content"``: the message text
    - ``"timestamp"``: ISO‑8601 datetime string
    - ``"message_id"``: unique identifier
    """

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        _ensure_data_dir(settings)
        self._path = _history_path(settings)
        self._entries: List[Dict[str, Any]] = self._load()

    # ------------------------------------------------------------------
    # Loading / saving
    # ------------------------------------------------------------------

    def _load(self) -> List[Dict[str, Any]]:
        """Load history from disk; return empty list on any failure."""
        try:
            if self._path.is_file():
                data = json.loads(self._path.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    return data
                return []
        except (json.JSONDecodeError, OSError):
            pass
        return []

    def _save(self) -> None:
        """Atomically write the current history to disk."""
        try:
            # Write to temp file first, then rename (atomic on POSIX;
            # on Windows we accept a best‑effort approach)
            tmp = self._path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._entries, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self._path)  # may silently fail on Windows if target locked
        except OSError:
            # If we can't write, we just stop tracking; the in‑memory
            # list still works for this session.
            pass

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def add(self, role: str, content: str, message_id: str) -> None:
        """Append a new entry to the history."""

        entry: Dict[str, Any] = {
            "role": role,
            "content": content,
            "timestamp": self._utc_now(),
            "message_id": message_id,
        }
        self._entries.append(entry)
        self._save()

    def get_recent(self, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """Return the most recent entries, optionally limited."""

        entries = self._entries
        if limit is not None and limit >= 0:
            entries = entries[-limit:]
        return entries

    def clear(self) -> None:
        """Remove all history from disk and memory."""
        self._entries = []
        try:
            if self._path.is_file():
                self._path.unlink()
        except OSError:
            pass

    def _utc_now(self) -> str:
        """Return current UTC ISO‑8601 timestamp."""
        from datetime import datetime, timezone
        return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# SeenMessages – anti‑flood / duplicate‑message dedup
# ---------------------------------------------------------------------------

class SeenMessages:
    """Track message IDs that have already been processed.

    Prevents the bot from replying to the same message twice (e.g. in
    case of retry logic or reconnection).
    """

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        _ensure_data_dir(settings)
        self._path = _seen_path(settings)
        self._ids: set[str] = self._load()

    def _load(self) -> set[str]:
        try:
            if self._path.is_file():
                data = json.loads(self._path.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    return set(str(item) for item in data)
                return set()
        except (json.JSONDecodeError, OSError):
            pass
        return set()

    def _save(self) -> None:
        try:
            tmp = self._path.with_suffix(".tmp")
            tmp.write_text(json.dumps(list(self._ids), ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self._path)
        except OSError:
            pass

    def is_seen(self, message_id: str) -> bool:
        """Return True if *message_id* has already been processed."""

        return message_id in self._ids

    def mark_seen(self, message_id: str) -> None:
        """Record that *message_id* has been processed."""

        self._ids.add(message_id)
        self._save()

    def clear(self) -> None:
        """Clear the seen‑messages set from disk and memory."""
        self._ids = set()
        try:
            if self._path.is_file():
                self._path.unlink()
        except OSError:
            pass


# ---------------------------------------------------------------------------
# RuntimeState – global bot state (AUTO_SEND flag, etc.)
# ---------------------------------------------------------------------------

class RuntimeState:
    """Global runtime state persisted to disk.

    Currently stores:
    - ``auto_send``: whether messages should be sent automatically
    - ``last_restart``: timestamp of the last bot start
    - ``settings_hash``: hash of the configuration used at startup
    """

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        _ensure_data_dir(settings)
        self._path = _state_path(settings)
        self._data: Dict[str, Any] = self._load()
        # Ensure expected keys exist
        self._data.setdefault("auto_send", False)
        self._data.setdefault("last_restart", self._utc_now())
        self._data.setdefault("settings_hash", "")

    def _load(self) -> Dict[str, Any]:
        try:
            if self._path.is_file():
                data = json.loads(self._path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
                return {}
        except (json.JSONDecodeError, OSError):
            pass
        return {}

    def _save(self) -> None:
        try:
            tmp = self._path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self._path)
        except OSError:
            pass

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def auto_send(self) -> bool:
        """Whether the bot should auto‑send responses."""

        return bool(self._data.get("auto_send", False))

    @auto_send.setter
    def auto_send(self, value: bool) -> None:
        self._data["auto_send"] = bool(value)
        self._save()

    @property
    def last_restart(self) -> str:
        """ISO‑8601 timestamp of the last bot start."""

        return self._data.get("last_restart", "")

    @last_restart.setter
    def last_restart(self, value: str) -> None:
        self._data["last_restart"] = value
        self._save()

    @property
    def settings_hash(self) -> str:
        """Hash of the configuration used at startup."""

        return self._data.get("settings_hash", "")

    @settings_hash.setter
    def settings_hash(self, value: str) -> None:
        self._data["settings_hash"] = value
        self._save()

    def clear(self) -> None:
        """Reset all runtime state."""
        self._data = {}
        self._data.setdefault("auto_send", False)
        self._data.setdefault("last_restart", self._utc_now())
        self._data.setdefault("settings_hash", "")
        self._save()

    @staticmethod
    def _utc_now() -> str:
        from datetime import datetime, timezone
        return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Convenience – single‑file accessors (used by bot.py & handlers)
# ---------------------------------------------------------------------------

def load_history(settings: Settings) -> HistoryStore:
    """Factory that returns a fresh :class:`HistoryStore` instance."""
    return HistoryStore(settings)


def load_seen_messages(settings: Settings) -> SeenMessages:
    """Factory that returns a fresh :class:`SeenMessages` instance."""
    return SeenMessages(settings)


def load_runtime_state(settings: Settings) -> RuntimeState:
    """Factory that returns a fresh :class:`RuntimeState` instance."""
    return RuntimeState(settings)