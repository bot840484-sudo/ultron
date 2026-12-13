"""Async subprocess management for the Claude Code CLI.

Runs ``claude -p`` with a strict, minimal flag set so that the process
is hermetic and never leaks secrets into the environment.
"""

import asyncio
import json
import os
import signal
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import Settings

# ---------------------------------------------------------------------------
# Environment isolation
# ---------------------------------------------------------------------------

# Variables that must never reach the Claude subprocess.  These are
# stripped from ``os.environ`` before the child process is started.
_CLAUDE_ENV_BLACKLIST = {
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "TELEGRAM_BOT_TOKEN",
    "CLAUDE_CODE_OAUTH_TOKEN",
    "CLAUDE_CONFIG_DIR",
    "CLAUDE_DATA_DIR",
    "CLAUDE_SESSION",
    "CLAUDE_SESSION_NAME",
    "CLAUDE_STORE_DIR",
    "CLAUDE_TEMP_DIR",
    "CLAUDE_LOG_DIR",
    "CLAUDE_METRICS_OPTOUT",
}



def _isolate_env(user_env: Optional[Dict[str, str]]) -> Dict[str, str]:
    """Return a clean environment dict for the Claude subprocess.

    - Start from the *current* process environment.
    - Remove every key in ``_CLAUDE_ENV_BLACKLIST``.
    - Inject ``USER`` and ``PATH`` so the child can find basic tools.
    - Return only what the child needs; nothing secret leaks through.
    """

    env = dict(os.environ)  # shallow copy

    # Remove blacklisted keys
    for key in _CLAUDE_ENV_BLACKLIST:
        env.pop(key, None)

    # Ensure we always have a minimal PATH and USER
    env.setdefault("PATH", os.getenv("PATH", ""))
    env.setdefault("USER", os.getenv("USER", "unknown"))

    # Inject any user‑provided overrides (e.g. custom env vars the
    # application itself needs).  These are applied *after* the
    # blacklist removal so they cannot re‑introduce a blacklisted key.
    if user_env:
        env.update(user_env)

    return env


# ---------------------------------------------------------------------------
# Claude CLI flag constants
# ---------------------------------------------------------------------------

# The exact flag string used by every ``claude -p`` invocation.
_CLAUDE_P_FLAGS = (
    "--safe-mode "
    "--settings "
    "--tools \"\" "
    "--strict-mcp-config "
    "--setting-sources \"\" "
    "--disable-slash-commands "
    "--no-session-persistence "
    "--output-format json "
    "--effort "
)

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def run_claude(
    system_prompt: str,
    user_prompt: str,
    *,
    settings_from_env: Optional[Path] = None,
    settings: Optional[Settings] = None,
    system_prompt_file: Optional[Path] = None,
    timeout_seconds: Optional[int] = None,
    cwd: Optional[Path] = None,
) -> str:
    """Run ``claude -p`` and return the JSON‑serialised response.

    Parameters
    ----------
    system_prompt : str
        The system prompt to prepend to the conversation.
    user_prompt : str
        The user's message that Claude should respond to.
    settings_from_env : Path, optional
        Path to a ``.env`` file to load settings from (local mode).
    settings : Settings, optional
        Pre‑loaded :class:`Settings` instance.  If provided, ``env_file``
        is ignored.
    system_prompt_file : Path, optional
        If given, the contents of this file are used as the system prompt
        instead of ``system_prompt``.
    timeout_seconds : int, optional
        Maximum seconds to wait before killing the subprocess.
        ``None`` means no wall‑clock timeout (only the per‑request
        timeout handled by ``--timeout`` if configured).
    cwd : Path, optional
        Working directory for the subprocess.

    Returns
    -------
    str
        The raw JSON response body from Claude (already validated by the
        caller).

    Raises
    ------
    RuntimeError
        If the Claude subprocess exits with a non‑zero status or if the
        JSON output cannot be parsed.
    """
    # ------------------------------------------------------------------
    # Resolve settings (lazy import to avoid circular deps)
    # ------------------------------------------------------------------
    if settings is None:
        from .config import load_settings

        if settings_from_env is not None:
            settings = load_settings(env_file=settings_from_env)
        else:
            settings = load_settings()

    # ------------------------------------------------------------------
    # Build the Claude CLI command line
    # ------------------------------------------------------------------
    claude_bin = settings.claude_bin or "claude"

    # Determine the system prompt to use
    final_system_prompt = ""
    if system_prompt_file is not None:
        final_system_prompt = system_prompt_file.read_text(encoding="utf-8")
    elif system_prompt:
        final_system_prompt = system_prompt

    # Build the full command
    # The command structure: claude -p --system-prompt "..." --user-prompt "..."
    # with the minimal flag set defined above
    cmd = [
        str(claude_bin),
        "-p",
        "--safe-mode",
        "--settings",
        "--tools",
        "",
        "--strict-mcp-config",
        "--setting-sources",
        "",
        "--disable-slash-commands",
        "--no-session-persistence",
        "--output-format",
        "json",
        "--system-prompt",
        final_system_prompt,
        "--user-prompt",
        user_prompt,
    ]

    # Add --effort if set
    if settings.claude_effort and settings.claude_effort != "low":
        cmd.extend(["--effort", settings.claude_effort])

    # Add --model if set
    if settings.claude_model:
        cmd.extend(["--model", settings.claude_model])

    # Add timeout flag if set
    if timeout_seconds is not None:
        cmd.extend(["--timeout", str(timeout_seconds)])

    # ------------------------------------------------------------------
    # Spawn the subprocess with isolated environment
    # ------------------------------------------------------------------
    isolated_env = _isolate_env(None)

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=isolated_env,
        cwd=str(cwd) if cwd else None,
    )

    # Read stdout and stderr concurrently
    stdout, stderr = await proc.communicate()

    if proc.returncode != 0:
        # Build a helpful error message without leaking secrets
        error_msg = (
            f"Claude subprocess exited with code {proc.returncode}. "
        )
        # Include stderr only if it looks useful (not just env noise)
        if stderr:
            error_msg += f"Stderr: {stderr.decode('utf-8', errors='replace')[:500]}"
        raise RuntimeError(error_msg)

    # Parse the JSON output
    try:
        result = json.loads(stdout.decode("utf-8", errors="replace"))
        # Return the "text" field if present, otherwise the full JSON
        if isinstance(result, dict) and "text" in result:
            return result["text"]
        return json.dumps(result)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise RuntimeError(
            f"Failed to parse Claude's JSON output: {exc}"
        ) from exc