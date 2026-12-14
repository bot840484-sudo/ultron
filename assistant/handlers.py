"""Message router and command handlers for the Telegram Business bot.

This module receives updates from the Telegram API and directs them to
the appropriate handler function.  It implements the ``/start`` command
and routes all other business messages through the core assistant
workflow in ``service.py``.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from .service import OnBusinessMessageResult, Outcome, on_business_message

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Allowed updates that the bot receives from Telegram
# ---------------------------------------------------------------------------

ALLOWED_UPDATES = ["message", "edited_message", "callback_query"]


# ---------------------------------------------------------------------------
# /start command handler
# ---------------------------------------------------------------------------

async def handle_start(user_first_name: str, user_language: str = "uz") -> str:
    """Return the response text for the /start command.

    Parameters
    ----------
    user_first_name : str
        The first name of the user who sent /start.
    user_language : str
        The detected/preferred language of the user.
    """

    # Language-specific welcome messages
    welcomes: dict[str, str] = {
        "uz": f"Salom, {user_first_name}! Men Telegram Business personal asistent botman. Yordam bera olaman!",
        "ru": f"Здравствуйте, {user_first_name}! Я бот-помощник для Telegram Business. Могу помочь!",
        "en": f"Hello, {user_first_name}! I'm a Telegram Business personal assistant bot. I can help you!",
    }

    return welcomes.get(user_language, welcomes["uz"])


# ---------------------------------------------------------------------------
# Main message routing entry point
# ---------------------------------------------------------------------------

async def handle_business_message(
    update: Dict[str, Any],
    *,
    settings: Any,
    bot_token: str,
) -> Optional[Outcome]:
    """Route a Telegram business message to the assistant workflow.

    This is called by the dispatcher after extracting the message text
    and metadata from the raw Telegram update.

    Parameters
    ----------
    update : Dict[str, Any]
        The raw Telegram update dict (as received from the Telegram API).
    settings : Any
        The bot's Settings instance (type‑checked at call site).
    bot_token : str
        The Telegram bot token (read‑only).

    Returns
    -------
    Optional[Outcome]
        The outcome from the assistant workflow, or None if the update
        was not a business message we should process.
    """

    # Extract message fields safely
    message = update.get("message")
    if not message:
        return None

    # Get the message text
    text = message.get("text")
    if not text:
        # Non‑text message (photo, document, etc.) – ignore for now
        logger.debug("Received non‑text update; ignoring")
        return None

    # Get the message ID for dedup
    message_id = str(message.get("message_id", ""))

    # Get user info
    from_user = message.get("from", {})
    user_first_name = from_user.get("first_name", "Foydalanuvchi")
    user_id = from_user.get("id", 0)

    # Determine language from the message text itself
    from .language import detect_language
    detected_language = detect_language(text) or "uz"

    # ------------------------------------------------------------------
    # Call the core assistant workflow
    # ------------------------------------------------------------------
    try:
        result = await on_business_message(
            message=text,
            message_id=message_id,
            sender_id=user_id,
            settings=settings,
            bot_token=bot_token,
            is_command=text.startswith("/"),
            command_text=text[1:].lstrip("/") if text.startswith("/") else "",
        )
    except Exception as exc:  # broad; we want to catch any unexpected error
        logger.exception(f"Unexpected error in on_business_message: {exc}")
        # Send an error response back to the user
        return Outcome.ERROR

    # ------------------------------------------------------------------
    # Handle the result based on outcome and AUTO_SEND setting
    # ------------------------------------------------------------------
    runtime_state_result = getattr(result, 'auto_send', False) if hasattr(result, 'auto_send') else False

    # In a full implementation, we'd check the runtime state's auto_send
    # For now, we return the outcome so the dispatcher can decide
    # whether to send immediately or return a preview to the user.

    return result.outcome