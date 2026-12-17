"""Choose a writable, sufficiently large parent for isolated report workspaces."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import tempfile


MIN_HEADROOM = 256 * 1024 * 1024


def source_size(root: Path, names=("skill", "experiment")) -> int:
    root = Path(root).resolve()
    ignored = {"report_audit", "__pycache__", ".venv", ".git"}
    return sum(path.stat().st_size for name in names for path in (root / name).rglob("*")
               if path.is_file() and not ignored.intersection(path.relative_to(root).parts)
               and path.suffix != ".pyc")


def _writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path, prefix=".solar-space-", delete=True):
            return True
    except OSError:
        return False


def choose_temp_parent(project_root: Path, required_bytes: int | None = None) -> Path:
    """Return an outside-project workspace parent with copy and output headroom."""
    project_root = Path(project_root).resolve()
    needed = required_bytes if required_bytes is not None else source_size(project_root)
    threshold = needed + max(MIN_HEADROOM, needed // 2)
    candidates = [Path(tempfile.gettempdir()).resolve(), project_root.parent.resolve()]
    checked = []
    for candidate in dict.fromkeys(candidates):
        if candidate == project_root or candidate.is_relative_to(project_root):
            continue
        try:
            free = shutil.disk_usage(candidate).free
        except OSError as exc:
            checked.append(f"{candidate}: {exc}")
            continue
        checked.append(f"{candidate}: {free} bytes free")
        if free >= threshold and _writable(candidate):
            return candidate
    raise OSError("No writable isolated workspace has enough free space; need "
                  f"{threshold} bytes. Checked: {'; '.join(checked)}")


def isolated_environment(base_env, parent: Path) -> dict[str, str]:
    env = dict(base_env)
    value = str(Path(parent).resolve())
    env.update(TMP=value, TEMP=value, TMPDIR=value)
    return env
