#!/usr/bin/env python3
"""Recover a small allowlist of derived evidence inside an isolated submission copy.

The manifest is the authority. Raw inputs and skill files are verified before a
generator runs. Regenerated files are accepted only when their bytes match the
already pinned SHA-256 values.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[2]
MANIFEST = "experiment/reproduction.json"
RECIPES = (
    ("source_review", "skill/scripts/source_review.py", (
        "experiment/source_review/summary.json",
    )),
    ("selection_trace", "skill/scripts/selection_trace.py", (
        "experiment/selection_trace/trace.csv",
        "experiment/selection_trace/candidate.json",
        "experiment/selection_trace/summary.json",
    )),
    ("model_inventory", "skill/scripts/model_inventory.py", (
        "experiment/model_inventory/model_inventory.csv",
        "experiment/model_inventory/summary.json",
    )),
    ("ranking_study", "skill/scripts/ranking_study.py", (
        "experiment/ranking_study/enrichment_metrics.csv",
        "experiment/ranking_study/test_rankings.csv",
        "experiment/ranking_study/holdout_enrichment.png",
        "experiment/ranking_study/summary.json",
    )),
    ("course_evidence", "skill/scripts/course_evidence.py", (
        "experiment/source_review/course_evidence.json",
    )),
)
RECOVERABLE = frozenset(path for _, _, paths in RECIPES for path in paths)


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inside(root: Path, relative: str) -> Path:
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError("Manifest path escapes isolated submission: " + relative)
    return path


def require_isolated(root: Path) -> None:
    value = os.environ.get("DHODH_ISOLATED_SUBMISSION", "")
    if not value or not Path(value).is_absolute():
        raise SystemExit("BLOCKED: DHODH_ISOLATED_SUBMISSION must be an absolute path")
    if Path(value).resolve() != root.resolve() or Path.cwd().resolve() != root.resolve():
        raise SystemExit("BLOCKED: recovery must run from the declared isolated submission root")


def manifest_entries(root: Path):
    path = inside(root, MANIFEST)
    raw = path.read_bytes()
    data = json.loads(raw)
    files = data.get("files")
    if not isinstance(files, list):
        raise ValueError("Reproduction manifest files must be a list")
    entries = {}
    for item in files:
        if not isinstance(item, dict):
            raise ValueError("Invalid reproduction manifest entry")
        relative, digest = item.get("path"), item.get("sha256")
        if (not isinstance(relative, str) or not isinstance(digest, str) or
                len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest) or
                relative in entries):
            raise ValueError("Invalid or duplicate reproduction manifest entry")
        entries[relative] = digest
    generator_scripts = {script for _, script, _ in RECIPES}
    required_pins = RECOVERABLE | generator_scripts
    missing_pins = sorted(required_pins - entries.keys())
    if missing_pins:
        raise SystemExit("BLOCKED: recovery assets or generators are not pinned: " +
                         ", ".join(missing_pins))
    if "report/recovery.json" in entries:
        raise SystemExit("BLOCKED: report/recovery.json must not be a pinned input")
    return path, raw, entries


def precheck(root: Path, entries: dict[str, str]):
    damaged = {}
    bad_inputs = []
    for relative, expected in entries.items():
        path = inside(root, relative)
        actual = sha256(path) if path.is_file() else None
        if actual == expected:
            continue
        if relative in RECOVERABLE:
            damaged[relative] = {"expected": expected, "actual": actual,
                                 "reason": "missing" if actual is None else "hash_mismatch"}
        else:
            bad_inputs.append({"path": relative, "expected": expected, "actual": actual,
                               "reason": "missing" if actual is None else "hash_mismatch"})
    if bad_inputs:
        raise SystemExit("BLOCKED: non-derived manifest input differs: " +
                         json.dumps(bad_inputs, ensure_ascii=False, separators=(",", ":")))
    return damaged


def link_or_copy(source: str, target: str):
    try:
        os.link(source, target)
    except OSError:
        shutil.copy2(source, target)


def stage_copy(root: Path, folder: Path) -> Path:
    stage = folder / "submission"
    stage.mkdir()
    for name in ("skill", "experiment"):
        shutil.copytree(root / name, stage / name, copy_function=link_or_copy,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    return stage


def generator_plan(damaged: dict[str, dict]):
    return [(name, script, paths) for name, script, paths in RECIPES
            if any(path in damaged for path in paths)]


def run_staged(root: Path, entries: dict[str, str], damaged: dict[str, dict]):
    plan = generator_plan(damaged)
    with tempfile.TemporaryDirectory(prefix="dhodh_recovery_", dir=root.parent) as folder:
        stage = stage_copy(root, Path(folder))
        # Never let a generator mutate a hard-linked derived file in the working copy.
        for _, _, paths in plan:
            for relative in paths:
                target = inside(stage, relative)
                if target.exists():
                    target.unlink()
        environment = dict(os.environ, DHODH_ISOLATED_SUBMISSION=str(stage),
                           PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
        environment.pop("UPSTAGE_API_KEY", None)
        logs = []
        for name, script, _ in plan:
            result = subprocess.run([sys.executable, "-B", script], cwd=stage,
                                    env=environment, text=True, capture_output=True,
                                    timeout=300, check=False)
            logs.append({"generator": name, "returncode": result.returncode,
                         "stdout": result.stdout[-1000:], "stderr": result.stderr[-1000:]})
            if result.returncode:
                raise RuntimeError("Derived generator failed: " + json.dumps(logs, ensure_ascii=False))
        # Every staged manifest file, including renderer-sensitive PNGs and summaries,
        # must be byte-identical to the pre-existing pin before a repair is copied.
        mismatches = []
        for relative, expected in entries.items():
            path = inside(stage, relative)
            actual = sha256(path) if path.is_file() else None
            if actual != expected:
                mismatches.append({"path": relative, "expected": expected, "actual": actual})
        if mismatches:
            raise RuntimeError("Regenerated bytes do not match pinned manifest: " +
                               json.dumps(mismatches, ensure_ascii=False, separators=(",", ":")))
        payloads = {relative: inside(stage, relative).read_bytes() for relative in damaged}
        return plan, logs, payloads


def install(root: Path, manifest_path: Path, manifest_raw: bytes, entries: dict[str, str],
            damaged: dict[str, dict], payloads: dict[str, bytes], plan, logs):
    backups = {relative: (inside(root, relative).read_bytes()
                          if inside(root, relative).is_file() else None)
               for relative in damaged}
    report = {
        "schema_version": 1, "status": "recovered", "isolated_root": str(root.resolve()),
        "manifest_sha256": hashlib.sha256(manifest_raw).hexdigest(),
        "repaired": sorted(damaged), "before": damaged,
        "generators": [name for name, _, _ in plan],
        "generator_returncodes": {item["generator"]: item["returncode"] for item in logs},
        "post_hashes": {relative: entries[relative] for relative in sorted(damaged)},
        "next_action": "continue with reproduce.py in this isolated working copy",
    }
    destination = inside(root, "report/recovery.json")
    report_backup = destination.read_bytes() if destination.is_file() else None
    report_part = destination.with_name(destination.name + ".recovery.part")
    installed = []
    try:
        for relative in sorted(damaged):
            target = inside(root, relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            part = target.with_name(target.name + ".recovery.part")
            if part.exists():
                raise RuntimeError("Stale recovery part exists: " + relative)
            with part.open("xb") as stream:
                stream.write(payloads[relative])
            if sha256(part) != entries[relative]:
                part.unlink()
                raise RuntimeError("Staged payload hash changed: " + relative)
            part.replace(target)
            installed.append(relative)
        if manifest_path.read_bytes() != manifest_raw:
            raise RuntimeError("Reproduction manifest changed during recovery")
        for relative, expected in entries.items():
            path = inside(root, relative)
            if not path.is_file() or sha256(path) != expected:
                raise RuntimeError("Post-recovery manifest mismatch: " + relative)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if report_part.exists():
            raise RuntimeError("Stale recovery report part exists")
        report_bytes = (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        with report_part.open("xb") as stream:
            stream.write(report_bytes)
        report_part.replace(destination)
        if manifest_path.read_bytes() != manifest_raw:
            raise RuntimeError("Reproduction manifest changed while writing recovery feedback")
        for relative, expected in entries.items():
            if sha256(inside(root, relative)) != expected:
                raise RuntimeError("Pinned hash changed while writing recovery feedback: " + relative)
    except Exception:
        report_part.unlink(missing_ok=True)
        if report_backup is None:
            destination.unlink(missing_ok=True)
        else:
            destination.write_bytes(report_backup)
        for relative in installed:
            target = inside(root, relative)
            if backups[relative] is None:
                target.unlink(missing_ok=True)
            else:
                target.write_bytes(backups[relative])
        raise
    return report


def recover(root: Path = ROOT):
    root = root.resolve()
    require_isolated(root)
    manifest_path, manifest_raw, entries = manifest_entries(root)
    damaged = precheck(root, entries)
    if not damaged:
        result = {"status": "clean", "repaired": [],
                  "manifest_sha256": hashlib.sha256(manifest_raw).hexdigest()}
        print(json.dumps(result, ensure_ascii=False))
        return result
    plan, logs, payloads = run_staged(root, entries, damaged)
    report = install(root, manifest_path, manifest_raw, entries, damaged, payloads, plan, logs)
    print(json.dumps({"status": report["status"], "repaired": report["repaired"]}, ensure_ascii=False))
    return report


if __name__ == "__main__":
    recover()
