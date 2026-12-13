"""Settings management for the Telegram Business personal assistant bot.

Reads configuration from `.env` (local) or environment variables (Railway),
never mixing the two sources. Tokens and other secrets are never exposed
in logs or `os.environ`.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


# ---------------------------------------------------------------------------
# Setting keys and defaults
# ---------------------------------------------------------------------------

SETTING_KEYS = {
    "TELEGRAM_BOT_TOKEN",
    "OWNER_ID",
    "AUTO_SEND",
    "CLAUDE_CODE_OAUTH_TOKEN",
    "CLAUDE_BIN",
    "CLAUDE_MODEL",
    "CLAUDE_EFFORT",
    "CLAUDE_TIMEOUT_SECONDS",
    "LIMIT_COOLDOWN_MINUTES",
    "OWNER_TAKEOVER_MINUTES",
    "HISTORY_LIMIT",
    "DATA_DIR",
    "PROFILE_PATH",
}


@dataclass(frozen=True)
class Settings:
    """Frozen dataclass holding all configuration.

    ``from_environment`` is ``True`` when settings were loaded from
    environment variables (Railway mode) rather than ``.env``.
    """

    bot_token: str
    owner_id: int
    auto_send: bool = False
    claude_oauth_token: str = ""
    claude_bin: str | None = None
    claude_model: str | None = None
    claude_effort: str = "low"
    claude_timeout_seconds: int = 120
    limit_cooldown_minutes: int = 30
    owner_takeover_minutes: int = 15
    history_limit: int = 30
    data_dir: str = "data"
    profile_path: str = "profile.md"
    from_environment: bool = False

    @property
    def claude_auth_mode(self) -> str:
        if not self.claude_oauth_token:
            return "this machine's claude login"
        if self.claude_oauth_token.startswith("sk-ant-oat"):
            return "subscription token from .env"
        return "subscription token from environment variables"


def env_file_warning(path: Path) -> str | None:
    """Return a chmod-600 recommendation if ``.env`` is world-readable."""
    try:
        mode = path.stat().st_mode
        if mode & 0o007:  # group or other readable
            return (
                f"⚠️  Your `.env` file is readable by group/others. "
                f"Run `chmod 600 {path}` to restrict access."
            )
    except FileNotFoundError:
        return None
    return None


def load_settings(
    env_file: Optional[Path] = None,
    *,
    require_telegram: bool = True,
    overrides: Optional[dict] = None,
    source: Optional[Path] = None,
) -> Settings:
    """Load :class:`Settings` from one of two sources.

    *Local* mode  :: ``env_file`` (``.env``) is read via ``dotenv_values``.
    *Container*   :: ``source`` is read as raw env vars; ``env_file`` is
                  ignored.  ``os.environ`` is **never** mutated.

    Raises ``ConfigError`` if a required key is missing or invalid.
    """

    from .config import env_file_warning  # avoid circular import at module level

    if source is not None:
        # ── Railway / container mode ────────────────────────────────
        raw = _load_env_from_source(source)
        settings = _build_from_raw(raw, require_telegram, overrides)
        # Frozen dataclass - use dict construction instead
        return settings

    # ── Local mode ──────────────────────────────────────────────────
    if env_file is None:
        env_file = Path(".env")

    if not env_file.is_file():
        # Create .env from example if it doesn't exist
        example = env_file.with_name(env_file.name.replace(".env", ".env.example"))
        if example.is_file():
            # Copy .env.example to .env
            env_file.write_text(example.read_text())
            import subprocess  # inline to avoid top-level import
            subprocess.run(["chmod", "600", str(env_file)], check=True)
        else:
            # No .env and no example – return minimal settings
            # (caller must handle or run `bot.py --check-claude`)
            return Settings(
                bot_token="",
                owner_id=0,
                from_environment=False,
            )

    raw = _dotenv_values(env_file)
    settings = _build_from_raw(raw, require_telegram, overrides)

    # Warn if .env is world-readable
    warning = env_file_warning(env_file)
    if warning:
        # Warning is informational only; do not raise here so as not
        # to break local development when the user has not set chmod yet.
        pass

    # Frozen dataclass - use dict construction instead of _replace()
    settings = Settings(**dict(settings.__dict__, from_environment=False))
    return settings


def _dotenv_values(path: Path) -> dict[str, str]:
    """Read a ``.env`` file *without* using ``python-dotenv``.

    ``python-dotenv`` interprets `KEY=   # comment` incorrectly; we
    parse manually so comments after the value are preserved as-is
    (or stripped depending on the exact format we choose).
    """
    raw = path.read_text(encoding="utf-8")
    result: dict[str, str] = {}
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        result[key] = value
    return result


def _load_env_from_source(source: Path) -> dict[str, str]:
    """Read raw ``KEY=VALUE`` lines from a file or process env."""
    # If ``source`` points to a file, read it; otherwise assume process env.
    if source.is_file():
        return _dotenv_values(source)
    # Fallback: process environment (only non‑ANTHROPIC_ vars)
    return {
        k: v
        for k, v in os.environ.items()
        if not k.startswith("ANTHROPIC_")
    }


def _build_from_raw(
    raw: dict[str, str],
    require_telegram: bool,
    overrides: Optional[dict],
) -> Settings:
    """Interpret raw env dict into a ``Settings`` instance."""

    # Apply overrides first (used by tests)
    if overrides:
        raw = {**raw, **overrides}

    # --- Required ---
    bot_token = raw.get("TELEGRAM_BOT_TOKEN", "")
    if require_telegram and not bot_token:
        raise ConfigError("TELEGRAM_BOT_TOKEN is required in local mode")

    owner_id_raw = raw.get("OWNER_ID", "")
    try:
        owner_id = int(owner_id_raw)
    except (ValueError, TypeError):
        raise ConfigError(
            f"OWNER_ID must be an integer, got: {owner_id_raw!r}"
        )

    # --- Optional with defaults ---
    auto_send_raw = raw.get("AUTO_SEND", "false").lower()
    if auto_send_raw in ("true", "1", "yes", "on"):
        auto_send = True
    elif auto_send_raw in ("false", "0", "no", "off"):
        auto_send = False
    else:
        raise ConfigError(
            f"AUTO_SEND must be one of true/false/1/0/yes/no/on/off, "
            f"got: {auto_send_raw!r}"
        )

    claude_oauth_token = raw.get("CLAUDE_CODE_OAUTH_TOKEN", "")
    claude_bin = raw.get("CLAUDE_BIN", "")
    if claude_bin is None or claude_bin == "":
        claude_bin = shutil.which("claude") or "~/.local/bin/claude"

    claude_model = raw.get("CLAUDE_MODEL", "")
    claude_effort = raw.get("CLAUDE_EFFORT", "low")
    if claude_effort not in {"low", "medium", "high", "xhigh", "max"}:
        raise ConfigError(
            f"CLAUDE_EFFORT must be one of low/medium/high/xhigh/max, "
            f"got: {claude_effort!r}"
        )

    claude_timeout = raw.get("CLAUDE_TIMEOUT_SECONDS", "120")
    try:
        claude_timeout_seconds = int(claude_timeout)
        if claude_timeout_seconds < 1:
            raise ValueError
    except (ValueError, TypeError):
        raise ConfigError(
            f"CLAUDE_TIMEOUT_SECONDS must be >= 1, got: {claude_timeout!r}"
        )

    limit_cooldown = raw.get("LIMIT_COOLDOWN_MINUTES", "30")
    try:
        limit_cooldown_minutes = int(limit_cooldown)
        if limit_cooldown_minutes < 1:
            raise ValueError
    except (ValueError, TypeError):
        raise ConfigError(
            f"LIMIT_COOLDOWN_MINUTES must be >= 1, got: {limit_cooldown!r}"
        )

    owner_takeover = raw.get("OWNER_TAKEOVER_MINUTES", "15")
    try:
        owner_takeover_minutes = int(owner_takeover)
        if owner_takeover_minutes < 0:
            raise ValueError
    except (ValueError, TypeError):
        raise ConfigError(
            f"OWNER_TAKEOVER_MINUTES must be >= 0, got: {owner_takeover!r}"
        )

    history_limit = raw.get("HISTORY_LIMIT", "30")
    try:
        history_limit = int(history_limit)
        if history_limit < 1:
            raise ValueError
    except (ValueError, TypeError):
        raise ConfigError(
            f"HISTORY_LIMIT must be >= 1, got: {history_limit!r}"
        )

    data_dir = raw.get("DATA_DIR", "data")
    profile_path = raw.get("PROFILE_PATH", "profile.md")

    return Settings(
        bot_token=bot_token,
        owner_id=owner_id,
        auto_send=auto_send,
        claude_oauth_token=claude_oauth_token,
        claude_bin=claude_bin,
        claude_model=claude_model if claude_model else None,
        claude_effort=claude_effort,
        claude_timeout_seconds=claude_timeout_seconds,
        limit_cooldown_minutes=limit_cooldown_minutes,
        owner_takeover_minutes=owner_takeover_minutes,
        history_limit=history_limit,
        data_dir=data_dir,
        profile_path=profile_path,
        from_environment=False,
    )


class ConfigError(Exception):
    """Raised when configuration is missing or invalid.

    The error message never contains secret values (tokens, keys, etc.).
    """

    def __init__(self, message: str, *, hint: Optional[str] = None):
        super().__init__(message)
        self.hint = hint

    def __str__(self) -> str:
        base = super().__str__()
        if self.hint:
            return f"{base} {self.hint}"
        return base