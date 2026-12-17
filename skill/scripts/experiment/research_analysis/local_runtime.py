"""Resolve optional, machine-local Python package bundles."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def prepend_vendor(name: str) -> Path | None:
    configured = os.environ.get("DHODH_LOCAL_RUNTIME", "").strip()
    if not configured:
        return None
    base = Path(configured).expanduser()
    candidate = (base / name).resolve()
    # The archived transformer bundle contains CPython 3.11 native wheels.
    # A different interpreter must use normally installed packages instead.
    if name == "transformer_deps" and sys.version_info[:2] != (3, 11):
        return None
    if candidate.is_dir():
        sys.path.insert(0, str(candidate))
        return candidate
    return None
