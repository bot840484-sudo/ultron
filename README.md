# Telegram Business Personal Assistant Bot

A personal Telegram Business assistant bot that uses the Claude Code CLI
(`claude -p`) for generating responses, rather than the Anthropic API
directly.

## Project Structure

```
telegram/
├── assistant/          # Core bot modules
│   ├── __init__.py
│   ├── config.py       # Settings management
│   ├── claude_cli.py   # Claude Code CLI subprocess handling
│   ├── language.py     # Language detection (uz/ru/en)
│   ├── prompts.py      # System prompt building
│   ├── store.py        # Persistent history/state
│   ├── service.py      # Core assistant workflow
│   └── handlers.py     # Message routing & commands
├── bot.py              # Entry point (--check-claude, --try, --settings-from-env)
├── requirements.txt    # Production dependencies
├── requirements-dev.txt # Development dependencies
├── .env.example       # Example environment variables (never commit!)
├── .dockerignore      # Docker build context filters
├── Dockerfile         # Railway deployment image
├── railway.json       # Railway deployment configuration
├── tests/             # Test suite
│   ├── __init__.py
│   ├── conftest.py
│   ├── test_business_updates.py
│   ├── test_claude_cli.py
│   └── test_config_and_language.py
└── profile.md         # User profile (defines bot personality/style)
```

## Quick Start (Local Development)

### 1. Clone / set up the project

```bash
# This project directory should contain all files listed above
cd telegram
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure environment

```bash
# Copy the example env file
cp .env.example .env

# Edit .env with your values:
#   - Get your TELEGRAM_BOT_TOKEN from @BotFather
#   - Get your OWNER_ID from Telegram (use @userinfobot)
#   - Run `claude setup-token` to get your CLAUDE_CODE_OAUTH_TOKEN
#   - Optionally set CLAUDE_MODEL, CLAUDE_EFFORT, etc.

# Important: make .env readable only by owner
chmod 600 .env
```

### 4. Verify Claude CLI works

```bash
python -m bot.py --check-claude
```

This should print a sample response from the Claude Code CLI, confirming
it's installed and functional.

### 5. Run the bot

```bash
# Preview mode (recommended — generates responses but doesn't send)
python -m bot.py

# Or with --try to test a specific message:
python -m bot.py --try "Salom, qanday yordam bera olaman?"
```

## Modes of Operation

### --check-claude
Verifies that the Claude Code CLI is installed and working on this machine.
Prints a sample response.

### --try <message>
Run a one‑off test: pass a message string and see Claude's response
printed to stdout. Useful for debugging and development.

### --settings-from-env
Dump the loaded settings for debugging / Railway variable verification.
Token values are intentionally omitted from the output.

## Deployment to Railway

### 1. Push to GitHub

Push this repository to a private GitHub repo.

### 2. Railway Setup

1. Create a new project on Railway
2. Select "Deploy from GitHub"
3. Choose this repository
4. Railway will auto‑detect the `Dockerfile` and build the image
5. Add Environment Variables in the Railway dashboard (matching the
   variables listed in `railway.json`):
   - `TELEGRAM_BOT_TOKEN` (secret)
   - `OWNER_ID` (number)
   - `AUTO_SEND` (boolean: true or false)
   - `CLAUDE_CODE_OAUTH_TOKEN` (secret — from `claude setup-token`)
   - Other optional vars as needed

6. Railway will deploy the container using:
   ```
   docker build . && python -m bot.py --settings-from-env
   ```

### 3. Verify Deployment

After deployment, check the logs to ensure the bot starts correctly:
```
python -m bot.py --settings-from-env
```
should print all settings (with token values redacted).

## Security

- **Never commit `.env` to version control** — it is covered by `.gitignore`
- The `.env` file should have `chmod 600` (owner‑read only)
- Claude OAuth token must never appear in logs or error messages
- The bot uses `claude -p` with `--output-format json` and environment
  isolation to prevent secret leakage
- All secrets are loaded from Railway Environment Variables in production,
  not from files

## Language Support

The bot detects and responds in three languages:

- **Uzbek (uz)** — default language
- **Russian (ru)**
- **English (en)**

Language detection is based on high‑frequency word sets. Respond in the
same language the user sends their message in.

## License

MIT — feel free to use, modify, and distribute this project.