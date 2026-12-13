#!/usr/bin/env python3
"""Entry point for the Telegram Business personal assistant bot.

This module is the main starting point.  It handles three modes of operation:

1. ``--check-claude``   – Verify that the Claude Code CLI is installed and
   working on this machine.
2. ``--try``             – Run a one‑off test: read a message from stdin,
   generate a Claude response, and print it to stdout.
3. ``--settings-from-env``  – Dump the loaded settings (for debugging /
   Railway variable verification).  Never prints secret values.

Only one mode may be active at a time.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

# Determine if running as part of the assistant package or directly
try:
    from .config import load_settings, ConfigError, Settings
    from .claude_cli import run_claude
    from .language import detect_language
    from .prompts import PromptBuilder, SKIP_TOKEN
    from .handlers import ALLOWED_UPDATES, handle_start, handle_business_message
    from .service import Outcome, Preview, on_business_message
    from .store import load_history, load_seen_messages, load_runtime_state, HistoryStore, SeenMessages, RuntimeState
    USE_RELATIVE_IMPORTS = True
except ImportError:
    # Direct execution - add project root to path
    if "." not in sys.path:
        sys.path.insert(0, ".")
    from config import load_settings, ConfigError, Settings
    from claude_cli import run_claude
    from language import detect_language
    from prompts import PromptBuilder, SKIP_TOKEN
    from handlers import ALLOWED_UPDATES, handle_start, handle_business_message
    from service import Outcome, Preview, on_business_message
    from store import load_history, load_seen_messages, load_runtime_state, HistoryStore, SeenMessages, RuntimeState
    USE_RELATIVE_IMPORTS = False

try:
    import colorama  # type: ignore[import-not-found]
    colorama.init()
except ImportError:
    pass


def build_parser() -> argparse.ArgumentParser:
    """Build and return the argument parser."""
    parser = argparse.ArgumentParser(
        description="Telegram Business personal assistant bot",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    group = parser.add_mutually_exclusive_group(required=True)

    group.add_argument(
        "--check-claude",
        action="store_true",
        help="Verify that the Claude Code CLI is installed and working.",
    )

    group.add_argument(
        "--try_",
        metavar="MESSAGE",
        help=(
            "Run a one‑off test: pass a message string and see Claude's "
            "response printed to stdout.  Example: "
            "python -m bot --try_ \"Salom, qanday yordam bera olaman?\""
        ),
    )

    group.add_argument(
        "--settings-from-env",
        action="store_true",
        help=(
            "Dump loaded settings (for debugging / Railway variable "
            "verification).  Token values are never printed."
        ),
    )

    parser.add_argument(
        "--message",
        metavar="MSG",
        default="",
        help=argparse.SUPPRESS,  # unused when not --try; kept for parity
    )

    return parser


async def _check_claude(settings: Settings) -> int:
    """Verify Claude Code CLI is installed and working."""
    try:
        result = await run_claude(
            system_prompt="You are a helpful assistant.",
            user_prompt="Say hello.",
            settings=settings,
            timeout_seconds=30,
        )
        print(f"✅ Claude Code CLI is working! Response: {result[:200]}")
        return 0
    except Exception as e:
        print(f"❌ Claude Code CLI failed: {e}")
        return 1


async def _try_mode(settings: Settings, message: str) -> int:
    """Run a one-off test with the given message."""
    from .prompts import build_system_prompt, build_user_prompt

    system_prompt = build_system_prompt(settings)
    user_prompt = build_user_prompt(message, settings)

    try:
        result = await run_claude(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            settings=settings,
            timeout_seconds=60,
        )
        print(f"🤖 Claude response: {result}")
        return 0
    except Exception as e:
        print(f"❌ Claude request failed: {e}")
        return 1


def _settings_from_env_mode(settings: Settings) -> int:
    """Dump loaded settings for debugging (never prints secret values)."""
    # Show all settings except token values
    setting_dict = {
        "owner_id": settings.owner_id,
        "auto_send": settings.auto_send,
        "claude_model": settings.claude_model,
        "claude_effort": settings.claude_effort,
        "claude_timeout_seconds": settings.claude_timeout_seconds,
        "limit_cooldown_minutes": settings.limit_cooldown_minutes,
        "owner_takeover_minutes": settings.owner_takeover_minutes,
        "history_limit": settings.history_limit,
        "data_dir": settings.data_dir,
        "profile_path": settings.profile_path,
        "from_environment": settings.from_environment,
        "claude_auth_mode": settings.claude_auth_mode,
    }
    print(json.dumps(setting_dict, indent=2, default=str))
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    """Entry point for ``bot.py``.

    Returns an exit code (0 = success, 1 = failure).
    """
    parser = build_parser()
    args = parser.parse_args(argv)

    # Load settings
    try:
        settings = load_settings()
    except ConfigError as exc:
        # If no .env exists and we're not in a special state, that's ok;
        # the bot will prompt the user later.
        if "TELEGRAM_BOT_TOKEN is required" in str(exc) and not args.settings_from_env:
            print(f"⚠️  Config warning: {exc}", file=sys.stderr)
            settings = Settings(bot_token="", owner_id=0, from_environment=False)
        else:
            print(f"❌ Config error: {exc}", file=sys.stderr)
            return 1

    # Route to the selected mode
    if args.check_claude:
        return asyncio.run(_check_claude(settings))

    if args.try_:
        if not args.message:
            # Read from stdin
            args.message = sys.stdin.read().strip()
        if not args.message:
            print(
                "⚠️  No message provided via --try or stdin. "
                "Pass a message string after --try, e.g.:",
                file=sys.stderr,
            )
            print("  python -m bot --try_ \"Salom, qanday yordam bera olaman?\"",
                  file=sys.stderr)
            return 1
        return asyncio.run(_try_mode(settings, args.message))

    if args.settings_from_env:
        return _settings_from_env_mode(settings)

    # Should never reach here thanks to mutually_exclusive_group(required=True)
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
