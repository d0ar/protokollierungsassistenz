"""
Prompt files shipped with the backend (prompt_*.txt in this directory).

The editable prompts live in the central settings (settings_store.py); these files
are their defaults. The extraction prompt is curated and not user-editable.
"""

from functools import lru_cache
from pathlib import Path

_PROMPT_DIR = Path(__file__).parent

EXTRACTION_PROMPT_FILE = "prompt_extraction.txt"


@lru_cache(maxsize=None)
def load_prompt(name: str) -> str:
    """Read a prompt file from the backend directory (cached per process)."""
    return (_PROMPT_DIR / name).read_text(encoding="utf-8").strip()
