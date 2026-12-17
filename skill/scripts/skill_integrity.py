"""Read-only skill preflight. Only an explicit author action updates the skill pins."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = "experiment/reproduction.json"
IGNORE = {"__pycache__", ".git", ".venv", ".pytest_cache", ".DS_Store", ".env"}
LINK = re.compile(r"\]\(\s*(?:<([^>]+)>|([^\s)]+))(?:\s+[\"'][^)]*[\"'])?\s*\)")
CODE_PATH = re.compile(r"\x60((?:skill|experiment)/[^\x60\n]+)\x60")


def _sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _inside(root, path):
    resolved = path.resolve()
    if not resolved.is_relative_to(root) or resolved != path.absolute():
        raise ValueError(f"Path escapes submission or uses an alias: {path}")
    return path


def _links(root, recoverable=()):
    entry = root / "skill/SKILL.md"
    if not entry.is_file():
        raise ValueError("Missing skill/SKILL.md")
    count = 0
    bad = []
    for lineno, line in enumerate(entry.read_text(encoding="utf-8-sig").splitlines(), 1):
        targets = [(entry.parent, m[1] or m[2]) for m in LINK.finditer(line)]
        targets += [(root, m[1]) for m in CODE_PATH.finditer(line)]
        for base, target in targets:
            url = urlsplit(target)
            if url.scheme in {"https", "http", "mailto"} or target.startswith("#"):
                continue
            path = unquote(url.path)
            if url.scheme or url.netloc or not path or "\\" in path or path.startswith("/"):
                bad.append(f"L{lineno} invalid local path {target}")
                continue
            # Resolve ../experiment relative to the skill entry. Never look in report
            # or in a parent checkout for inputs that should be in the submission.
            item = Path(os.path.normpath(base / path))
            if not item.is_relative_to(root) or item.relative_to(root).parts[:1] not in (
                    ("skill",), ("experiment",)):
                bad.append(f"L{lineno} outside skill or experiment: {target}")
                continue
            _inside(root, item)
            # Windows otherwise accepts case mismatches that break a Linux clone.
            current = root
            for part in item.relative_to(root).parts:
                if item.relative_to(root).as_posix() in recoverable and not item.exists():
                    break
                if not current.is_dir() or not any(p.name == part for p in current.iterdir()):
                    bad.append(f"L{lineno} missing or wrong case: {target}")
                    break
                current /= part
            count += 1
    if bad:
        raise ValueError("Broken skill/SKILL.md references: " + "; ".join(bad))
    return count


def _scan(root, *, sync=False, recoverable=()):
    manifest = _inside(root, root / MANIFEST)
    original = manifest.read_bytes()
    index = json.loads(original)
    if not isinstance(index, dict) or index.get("schema_version") != 1 or not isinstance(index.get("files"), list):
        raise ValueError("Invalid experiment/reproduction.json schema")
    pins = {}
    for row in index["files"]:
        key = row.get("path") if isinstance(row, dict) else None
        if (not isinstance(key, str) or not key.startswith(("experiment/", "skill/"))
                or any(p in {"", ".", ".."} for p in key.split("/")) or "\\" in key or ":" in key
                or key in pins or not isinstance(row.get("sha256"), str)
                or not re.fullmatch("[0-9a-f]{64}", row["sha256"])):
            raise ValueError(f"Invalid or duplicate pin: {key}")
        pins[key] = row
    if "skill/SKILL.md" not in pins:
        raise ValueError("Missing mandatory skill/SKILL.md pin")
    actual = {}
    skill = _inside(root, root / "skill")
    for path in sorted(skill.rglob("*")):
        rel = path.relative_to(root)
        if IGNORE.intersection(rel.parts) or path.name.startswith("._") or path.suffix == ".pyc":
            continue
        _inside(root, path)
        if path.is_file():
            actual[rel.as_posix()] = _sha(path)
    missing = sorted(k for k in pins if k.startswith("skill/") and k not in actual)
    if missing:
        raise ValueError("Restore missing pinned files before replay or sync: " + ", ".join(missing))
    refs = _links(root, recoverable)
    changed = sorted(k for k, digest in actual.items() if pins.get(k, {}).get("sha256") != digest)
    if changed and not sync:
        raise ValueError("Unpinned or changed skill files: " + ", ".join(changed)
                         + ". Restore the submitted originals. Only the author may sync reviewed changes.")
    if sync:
        # This operation is not a way to bless a modified experiment or a partial copy.
        for key, row in pins.items():
            if key.startswith("experiment/"):
                path = _inside(root, root / key)
                if not path.is_file() or _sha(path) != row["sha256"]:
                    raise ValueError(f"Missing or changed experiment evidence: {key}. Sync refused.")
        for key in changed:
            if key in pins:
                pins[key]["sha256"] = actual[key]
            else:
                index["files"].append({"path": key, "sha256": actual[key]})
        if changed:
            updated = (json.dumps(index, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            with tempfile.NamedTemporaryFile(dir=manifest.parent, delete=False) as tmp:
                staging = Path(tmp.name)
                tmp.write(updated)
            try:
                if manifest.read_bytes() != original:
                    raise ValueError("Reproduction manifest changed concurrently. Retry after review.")
                os.replace(staging, manifest)
            finally:
                staging.unlink(missing_ok=True)
    return dict(status="synced" if sync and changed else "clean", skill_files=len(actual),
                references=refs, updated=changed, manifest_sha256=_sha(manifest))


def check_skill(root=ROOT, *, recoverable=()):
    """Check the local skill against the pre-existing pins, without writing any files."""
    return _scan(Path(root).resolve(),recoverable=recoverable)


def sync_skill(root=ROOT):
    """Author maintenance only. No generation or replay path may call this function."""
    return _scan(Path(root).resolve(), sync=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sync-skill", action="store_true", help="Author only: pin reviewed skill changes.")
    args = parser.parse_args()
    try:
        print(json.dumps(sync_skill() if args.sync_skill else check_skill(), ensure_ascii=False))
    except (OSError, ValueError) as error:
        raise SystemExit("BLOCKED: " + str(error))
