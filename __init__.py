"""Telegram Business personal assistant bot.

Root package init - enables both python -m bot and python bot.py execution.
Handles sys.path setup for Python 3.7 compatibility.
"""

import sys
from pathlib import Path

# Get the directory where this __init__.py lives (project root)
PROJECT_ROOT = Path(__file__).parent.resolve()

# Add project root to the start of sys.path so sibling modules are findable
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Add the assistant subpackage path so relative imports from bot.py work
ASSISTANT_DIR = PROJECT_ROOT / "assistant"
if str(ASSISTANT_DIR) not in sys.path:
    sys.path.insert(0, str(ASSISTANT_DIR))

# Also add the parent of the assistant package for direct execution fallback
# (when bot.py falls back to plain imports like "from config import ...")
PARENT_OF_ASSISTANT = PROJECT_ROOT.parent
if str(PARENT_OF_ASSISTANT) not in sys.path:
    sys.path.insert(0, str(PARENT_OF_ASSISTANT))
