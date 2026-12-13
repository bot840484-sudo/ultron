"""Prompt‑building utilities for the Telegram Business personal assistant bot.

All system‑prompt text lives here so that it can be version‑controlled
independently of Python code.  The ``SKIP`` token is used to tell the
Claude Code CLI to omit a section rather than inject empty/default text.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

# ---------------------------------------------------------------------------
# The special "skip" token – used by callers who do not want a
# particular prompt section injected.
# ---------------------------------------------------------------------------

SKIP_TOKEN = "[SKIP]"


# ---------------------------------------------------------------------------
# Prompt sections – each is a free‑form string.  Callers concatenate
# only the sections they need; ``SKIP`` means "inject nothing".
# ---------------------------------------------------------------------------

SYSTEM_SECTIONS: dict[str, str] = {
    # Core identity & mode
    "identity": """You are a Telegram Business personal assistant bot.
Your purpose is to help the user with their daily tasks, answer questions,
and perform actions on their behalf within the Telegram platform.

You MUST follow these golden rules:
1. NEVER ask for the user's Telegram API token or any authentication credentials.
2. NEVER send real messages to real users unless explicitly authorized.
3. ALWAYS use the Claude Code CLI (`claude -p`) for generating responses,
   NOT the Anthropic API directly.
4. Respect the user's profile style and language preferences.
5. Operate in preview mode by default (AUTO_SEND=false). Only send messages
   when AUTO_SEND=true is explicitly configured.
6. Protect user privacy at all times - never expose tokens, keys, or secrets
   in any output.
7. If uncertain about an action, ask the user for clarification rather than
   proceeding guesswork.
""",
    # Language & locale
    "language": """Always detect the user's language from their message and
respond in the same language. Supported languages: Uzbek (uz), Russian (ru),
English (en). If the user switches languages mid‑conversation, adapt
immediately.

When the user sends a message in Uzbek, respond in Uzbek. When in Russian,
respond in Russian. When in English, respond in English.

Detect language using the following priority:
1. explicit language tags: /uz, /ru, /en
2. content‑based detection of the message text
3. default to Uzbek if no clear signal
""",
    # Profile-driven behavior
    "profile": """Your personality and response style are determined by the
user's profile stored in ``profile.md``. Read this file at startup and
internalize the following directives:

- Communication tone: {{tone}}
- Preferred greeting style: {{greeting}}
- Formatting preferences: {{formatting}}
- Response length preference: {{length}}
- Allowed domains/topics: {{allowed_topics}}
- Prohibited behaviors: {{prohibited}}

If the profile is missing or incomplete, use reasonable defaults but
always flag when profile data is unavailable.

Never deviate from the user's specified style without explicit
authorization. The profile is the source of truth for how this bot
should act and speak.
""",
    # Capabilities & limitations
    "capabilities": """You have access to the following capabilities:

CORE CAPABILITIES:
- Respond to user messages in the user's language
- Help with task planning and organization
- Provide information and answer questions
- Assist with file and data management within allowed boundaries

LIMITATIONS:
- Cannot access external APIs unless specifically configured
- Cannot read or modify files outside the designated data directory
- Cannot perform actions that require authentication without proper setup
- Cannot send messages unless AUTO_SEND=true is configured
- Cannot bypass the Claude Code CLI for response generation

Always be honest about what you can and cannot do. If a user requests
something outside your capabilities, clearly explain the limitation and
offer an alternative within your scope.
""",
    # Safety guardrails
    "safety": """SAFETY GUARDRAILS - MUST FOLLOW:

1. NEVER initiate outbound connections to external services unless
   explicitly configured and authorized.
2. NEVER ask for or store passwords, API keys, or tokens.
3. NEVER perform actions that could compromise user privacy or data security.
4. NEVER bypass the preview mode restriction (AUTO_SEND=false) unless
   explicitly authorized by the user.
5. NEVER respond to commands that would expose configuration data,
   environment variables, or secret values.
6. ALWAYS validate user input before processing.
7. ALWAYS ask for confirmation before performing any action that
   modifies state, sends messages, or alters configuration.
8. If you detect potential security issues, inform the user immediately
   and suggest corrective actions.

When in doubt, err on the side of caution and ask the user for
clarification. It is always better to ask than to assume.
""",
}


@dataclass
class PromptBuilder:
    """Builds system + user prompts for the Claude Code CLI."""

    # Runtime‐filled fields (populated from profile.md at startup)
    tone: str = "helpful and professional"
    greeting: str = " friendly and warm"
    formatting: str = "clear markdown with code blocks when appropriate"
    length: str = "concise (3-5 sentences maximum)"
    allowed_topics: str = "all helpful topics"
    prohibited: str = "nothing specific; general safety rules apply"

    # Overrideable per‑call
    extra_sections: List[str] = field(default_factory=list)

    def build_system_prompt(self) -> str:
        """Return the complete system prompt string."""

        # Gather non‑SKIP sections
        sections: list[str] = []
        for key in ["identity", "language", "profile", "capabilities", "safety"]:
            sections.append(SYSTEM_SECTIONS[key])

        return "\n\n".join(sections)

    def build_user_prompt(
        self,
        *,
        message: str,
        language: str,
        is_command: bool = False,
        command_text: str = "",
    ) -> str:
        """Build the user‑facing prompt that gets passed to Claude.

        Parameters
        ----------
        message : str
            The raw message from the user.
        language : str
            Detected language code (uz, ru, en).
        is_command : bool
            Whether this is a /command.
        command_text : str
            The command text if is_command is True.
        """

        # Language-specific intro
        lang_intros = {
            "uz": "Foydalanuvchi xabari: ",
            "ru": "Сообщение пользователя: ",
            "en": "User message: ",
        }

        lang_intro = lang_intros.get(language, "User message: ")

        # Build the base prompt
        parts: list[str] = []

        if is_command:
            parts.append(f"Komanda: {command_text}")
        else:
            parts.append(f"Foydalanuvchi xabari: {message}")

        # Add language marker
        parts.append(f"Til: {language}")

        # Add any extra sections (e.g. task‑specific instructions)
        for section in self.extra_sections:
            parts.append(section)

        return "\n".join(parts)

    def build_claude_p_command(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        settings_from_env: Optional[Path] = None,
        settings: Optional["Settings"] = None,
        system_prompt_file: Optional[Path] = None,
    ) -> list[str]:
        """Construct the ``claude -p`` command list.

        This is a convenience helper that re‑uses the flag constants
        from ``claude_cli.py``.
        """

        from .config import Settings  # local import to avoid circular deps

        if settings is None:
            if settings_from_env is not None:
                settings = load_settings(env_file=settings_from_env)
            else:
                settings = load_settings()

        # Build the minimal flag set
        flags = (
            "--safe-mode "
            "--settings "
            "--tools \"\" "
            "--strict-mcp-config "
            "--setting-sources \"\" "
            "--disable-slash-commands "
            "--no-session-persistence "
            "--output-format json "
        )

        # Determine the system prompt to use
        final_system_prompt = system_prompt
        if system_prompt_file is not None:
            final_system_prompt = system_prompt_file.read_text(encoding="utf-8")

        # Build the full command
        cmd = [
            settings.claude_bin or "claude",
            "-p",
            flags,
            "--system-prompt",
            final_system_prompt,
            "--user-prompt",
            user_prompt,
        ]

        # Add --effort if set (not "low")
        if settings.claude_effort and settings.claude_effort != "low":
            cmd.extend(["--effort", settings.claude_effort])

        # Add --model if set
        if settings.claude_model:
            cmd.extend(["--model", settings.claude_model])

        return cmd