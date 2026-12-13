"""Telegram Business personal assistant bot package.

Contains all core modules for the bot:
- config: Settings management
- claude_cli: Claude Code CLI subprocess handling
- language: Language detection
- prompts: System prompt building
- store: Persistent history/state
- service: Core assistant workflow
- handlers: Message routing & commands
"""

from .config import load_settings, Settings, ConfigError
from .claude_cli import run_claude
from .language import detect_language
from .prompts import PromptBuilder, SKIP_TOKEN
from .store import load_history, load_seen_messages, load_runtime_state, HistoryStore, SeenMessages, RuntimeState
from .service import Outcome, Preview, OnBusinessMessageResult, on_business_message
from .handlers import ALLOWED_UPDATES, handle_start, handle_business_message

__all__ = [
    "load_settings",
    "Settings",
    "ConfigError",
    "run_claude",
    "detect_language",
    "PromptBuilder",
    "SKIP_TOKEN",
    "load_history",
    "load_seen_messages",
    "load_runtime_state",
    "HistoryStore",
    "SeenMessages",
    "RuntimeState",
    "Outcome",
    "Preview",
    "OnBusinessMessageResult",
    "on_business_message",
    "ALLOWED_UPDATES",
    "handle_start",
    "handle_business_message",
]