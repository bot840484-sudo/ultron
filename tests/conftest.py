"""Pytest configuration and fixtures for the Telegram Business bot tests.

Fixtures:
- settings: A Settings instance loaded from a temporary .env file.
- caplog_handler: Configured logger handler for test output.
"""

import json
import os
import tempfile
from pathlib import Path

import pytest

from assistant.config import load_settings, Settings, ConfigError


@pytest.fixture
def temp_dir():
    """Provide a temporary directory path for each test."""
    with tempfile.TemporaryDirectory() as tmp:
        yield Path(tmp)


@pytest.fixture
def sample_env_file(temp_dir):
    """Create a temporary .env file and return its path.

    The file contains sample values suitable for most tests.
    """
    env_path = temp_dir / ".env"
    env_path.write_text(
        "# Sample .env for testing\n"
        "TELEGRAM_BOT_TOKEN=123456789:ABCdefGHIjklMNO\n"
        "OWNER_ID=123456789\n"
        "AUTO_SEND=false\n"
        "CLAUDE_EFFORT=low\n"
        "LIMIT_COOLDOWN_MINUTES=30\n"
        "OWNER_TAKEOVER_MINUTES=15\n"
        "HISTORY_LIMIT=30\n"
        "DATA_DIR=data\n"
        "PROFILE_PATH=profile.md\n"
    )
    return env_path


@pytest.fixture
def settings_from_env_file(sample_env_file):
    """Return a Settings instance loaded from the temporary .env file."""
    return load_settings(env_file=sample_env_file)


@pytest.fixture
def settings():
    """Return a basic Settings instance (local mode, no .env required)."""
    # This returns a minimal Settings; tests that need full config
    # should use the `settings_from_env_file` fixture instead.
    return Settings(
        bot_token="123456789:ABCdefGHIjklMNO",
        owner_id=123456789,
        from_environment=False,
    )


@pytest.fixture
def mock_settings():
    """Return a Settings instance with defaults for mocking purposes."""
    return Settings(
        bot_token="",
        owner_id=0,
        from_environment=False,
    )