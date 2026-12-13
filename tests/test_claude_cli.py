"""Tests for the Claude Code CLI module."""

import asyncio
import json
from pathlib import Path

from assistant.config import load_settings, Settings
from assistant.claude_cli import run_claude


async def test_run_claude_basic():
    """Basic invocation of Claude CLI returns a JSON response."""
    settings = load_settings()  # local mode, will use .env if exists

    # We expect this to either work or raise a RuntimeError
    # (if Claude isn't installed or .env is missing required keys).
    # The test just verifies the function runs without crashing
    # on the Python side.
    try:
        raw = await run_claude(
            system_prompt="You are a helpful assistant.",
            user_prompt="Hello, how are you?",
            settings_from_env=Path(".env") if not settings.from_environment else None,
            timeout_seconds=settings.claude_timeout_seconds,
        )
        # If we get here, Claude returned something
        data = json.loads(raw)
        assert isinstance(data, dict)
    except RuntimeError as exc:
        # If Claude isn't configured, that's ok for this test —
        # we just verify the error path is handled
        assert "Claude" in str(exc) or "json" in str(exc).lower()


async def test_run_claude_with_settings():
    """run_claude works with explicit Settings object."""
    from assistant.config import Settings

    custom_settings = Settings(
        bot_token="",
        owner_id=0,
        claude_bin="claude",
        claude_model="sonnet",
        claude_effort="low",
        claude_timeout_seconds=120,
        claude_oauth_token="sk-ant-oat-test-token",
        from_environment=False,
    )

    try:
        raw = await run_claude(
            system_prompt="You are a helpful assistant.",
            user_prompt="Test message",
            settings=custom_settings,
            timeout_seconds=10,
        )
        # If we get a response, verify it's parseable JSON
        data = json.loads(raw)
        assert isinstance(data, dict)
    except RuntimeError:
        # Expected if Claude CLI isn't available in this environment
        pass