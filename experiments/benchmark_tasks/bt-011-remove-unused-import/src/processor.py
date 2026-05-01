"""Data processor — has unused imports that must be removed."""
from __future__ import annotations

import os          # unused
import sys         # unused
import json        # used
import re          # unused
from typing import Any


def parse_json(raw: str) -> Any:
    """Parse a JSON string and return the result."""
    return json.loads(raw)


def slugify(text: str) -> str:
    """Convert text to a URL-safe slug."""
    text = text.lower().strip()
    return "-".join(text.split())
