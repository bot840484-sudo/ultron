"""Core assistant logic: message processing, Claude CLI invocation, and outcome
management.

This module orchestrates the workflow when a new business message arrives:
1. Detect the user's language
2. Build system + user prompts
3. Call the Claude Code CLI
4. Parse the response
5. Return an :class:`Outcome` indicating what happened
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .config import Settings, ConfigError, load_settings
from .claude_cli import run_claude
from .language import detect_language
from .prompts import PromptBuilder, SKIP_TOKEN
from .store import load_history, load_seen_messages, load_runtime_state, HistoryStore, SeenMessages, RuntimeState

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Outcome enum – what the bot does after processing a message
# ---------------------------------------------------------------------------

class Outcome(str):
    """What the bot should do after processing a message."""

    NONE = "none"           # No action needed; just logged
    RESPOND = "respond"     # Generate and (possibly) send a reply
    PREVIEW = "preview"     # Generate a preview only (AUTO_SEND=false)
    ERROR = "error"         # Something went wrong; inform the user
    IGNORE = "ignore"       # Don't process this message (e.g. duplicate)


@dataclass
class Preview:
    """A generated response that has NOT been sent yet.

    Used when AUTO_SEND=false (preview mode).  The caller can inspect
    the text and decide whether to send it manually or via /send.
    """

    text: str
    language: str
    outcome: Outcome = Outcome.PREVIEW


@dataclass
class OnBusinessMessageResult:
    """Result of :meth:`on_business_message`.

    Attributes
    ----------
    outcome : Outcome
        What the bot should do next.
    preview : Preview, optional
        Populated when ``outcome`` is ``PREVIEW`` or ``RESPOND``
        (in preview mode).  ``None`` otherwise.
    send_immediately : bool
        True if the response should be sent immediately (AUTO_SEND=true).
    """

    outcome: Outcome
    preview: Optional[Preview] = None
    send_immediately: bool = False


# ---------------------------------------------------------------------------
# Main workflow entry point
# ---------------------------------------------------------------------------

async def on_business_message(
    message: str,
    message_id: str,
    sender_id: int,
    *,
    settings: Settings,
    bot_token: str,
    is_command: bool = False,
    command_text: str = "",
) -> OnBusinessMessageResult:
    """Process a new business message from Telegram.

    The full workflow:
    1. Skip already‑seen messages
    2. Detect the user's language
    3. Load / build the prompt (system + user)
    4. Call the Claude Code CLI via ``run_claude``
    5. Parse the JSON response
    6. Return an :class:`OnBusinessMessageResult`

    Parameters
    ----------
    message : str
        The raw text of the incoming message.
    message_id : str
        Unique identifier for this Telegram message (e.g. from
        ``message.message_id``).
    settings : Settings
        The bot's configuration.
    bot_token : str
        The Telegram bot token (read only; never exposed in logs).
    is_command : bool
        Whether ``message`` starts with a ``/`` command.
    command_text : str
        The command text without the leading ``/``, if applicable.

    Returns
    -------
    OnBusinessMessageResult
        The result containing the outcome, preview text, and whether
        to send immediately.
    """

    # ------------------------------------------------------------------
    # 0. Quick: if the message was already seen, ignore it
    # ------------------------------------------------------------------
    seen = load_seen_messages(settings)
    if seen.is_seen(message_id):
        logger.debug(f"Message {message_id} already seen; ignoring")
        return OnBusinessMessageResult(outcome=Outcome.IGNORE)

    # ------------------------------------------------------------------
    # 0b. Quick: only respond to messages from the owner
    # ------------------------------------------------------------------
    if sender_id != settings.owner_id:
        logger.debug(f"Message from {sender_id} is not from owner; ignoring")
        return OnBusinessMessageResult(outcome=Outcome.IGNORE)

    # ------------------------------------------------------------------
    # 1. Detect language
    # ------------------------------------------------------------------
    language = detect_language(message)
    if language is None:
        # Fallback to Uzbek as default
        language = "uz"

    # ------------------------------------------------------------------
    # 2. Build prompts
    # ------------------------------------------------------------------
    prompt_builder = PromptBuilder()

    system_prompt = prompt_builder.build_system_prompt()

    user_prompt = prompt_builder.build_user_prompt(
        message=message,
        language=language,
        is_command=is_command,
        command_text=command_text,
    )

    # ------------------------------------------------------------------
    # 3. Call Claude Code CLI
    # ------------------------------------------------------------------
    try:
        raw_response = await run_claude(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            settings_from_env=Path(".env") if not settings.from_environment else None,
            timeout_seconds=settings.claude_timeout_seconds,
        )
    except RuntimeError as exc:
        logger.error(f"Claude CLI error: {exc}")
        return OnBusinessMessageResult(
            outcome=Outcome.ERROR,
            preview=Preview(
                text=f"Xatlik: Claude CLI xatosi yuz berdi: {exc}",
                language=language,
            ),
            send_immediately=False,
        )

    # ------------------------------------------------------------------
    # 4. Parse the response
    # ------------------------------------------------------------------
    # The Claude Code CLI with ``--output-format json`` returns a JSON
    # object.  We expect a top‑level ``"text"`` field containing the
    # assistant's reply.
    try:
        response_data = json.loads(raw_response)
    except (json.JSONDecodeError, TypeError) as exc:
        logger.error(f"Failed to parse Claude's JSON: {exc}")
        return OnBusinessMessageResult(
            outcome=Outcome.ERROR,
            preview=Preview(
                text="Xatlik: Jaob javobi JSON formatida emas",
                language=language,
            ),
            send_immediately=False,
        )

    generated_text = response_data.get("text", "")

    if not generated_text:
        # Empty response – treat as "no action"
        return OnBusinessMessageResult(
            outcome=Outcome.NONE,
            send_immediately=False,
        )

    # ------------------------------------------------------------------
    # 5. Return outcome
    # ------------------------------------------------------------------
    # Mark the message as seen so we don't process it again
    seen.mark_seen(message_id)

    # Determine auto‑send setting
    runtime = load_runtime_state(settings)
    auto_send = runtime.auto_send

    if auto_send:
        # Send immediately
        return OnBusinessMessageResult(
            outcome=Outcome.RESPOND,
            preview=Preview(
                text=generated_text,
                language=language,
            ),
            send_immediately=True,
        )
    else:
        # Preview mode – generate text but don't send automatically
        return OnBusinessMessageResult(
            outcome=Outcome.PREVIEW,
            preview=Preview(
                text=generated_text,
                language=language,
            ),
            send_immediately=False,
        )