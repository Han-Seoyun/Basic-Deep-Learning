#!/usr/bin/env python3
"""Replay the full ADMET/property filter from compact per-row bit masks."""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
FILTERS = ROOT / "experiment" / "expanded_screen" / "filters"
SCORED = ROOT / "experiment" / "expanded_screen" / "inputs" / "scored_predictions.csv.gz"
EXPECTED = {
    "ChEMBL": {
        "failed_input": 15, "physchem": 892_046, "solubility": 505_525,
        "toxicity": 1_331_730, "pass": 168_503,
    },
    "REINVENT": {
        "physchem": 470, "solubility": 244, "toxicity": 911, "pass": 322,
    },
}


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def bit(mask: pd.Series, index: int) -> pd.Series:
    return (mask.astype("uint16") & (1 << index)).ne(0)


def first_reason(frame: pd.DataFrame, bits: dict[str, int]) -> pd.Series:
    mask = frame.filter_mask
    reason = pd.Series("pass", index=frame.index)
    toxicity = bit(mask, bits["AMES"]) | bit(mask, bits["hERG"]) | bit(mask, bits["DILI"])
    reason.loc[toxicity] = "toxicity"
    reason.loc[bit(mask, bits["logS"])] = "solubility"
    physchem = (
        bit(mask, bits["mw"]) | bit(mask, bits["logP"]) |
        bit(mask, bits["HBA"]) | bit(mask, bits["HBD"]) |
        bit(mask, bits["TPSA"])
    )
    reason.loc[physchem] = "physchem"
    reason.loc[bit(mask, bits["missing"])] = "missing"
    reason.loc[bit(mask, bits["status_failed"])] = "failed_input"
    return reason


def main() -> None:
    flags = FILTERS / "filter_flags.csv.gz"
    provenance_path = FILTERS / "source_provenance.json"
    if not flags.is_file() or not provenance_path.is_file() or not SCORED.is_file():
        raise SystemExit("BLOCKED: compact filter inputs are incomplete")
    provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
    if digest(flags) != provenance["output"]["sha256"]:
        raise SystemExit("BLOCKED: compact filter flags changed")
    bits = provenance["bit_definitions"]
    counts: dict[str, Counter] = {}
    pass_ids: dict[str, set[str]] = {}
    rows = 0
    for frame in pd.read_csv(
        flags, dtype={"source": "category", "id": "string", "filter_mask": "uint16"},
        chunksize=100_000,
    ):
        rows += len(frame)
        frame["reason"] = first_reason(frame, bits)
        for source, group in frame.groupby("source", observed=True):
            label = str(source)
            counts.setdefault(label, Counter()).update(group.reason)
            passed = group.loc[group.reason.eq("pass"), "id"]
            pass_ids.setdefault(label, set()).update(passed)
    if rows != 2_899_766:
        raise SystemExit(f"BLOCKED: unexpected filter rows {rows}")
    normalized = {
        source: {reason: int(value) for reason, value in sorted(values.items())}
        for source, values in sorted(counts.items())
    }
    if normalized != EXPECTED:
        raise SystemExit(f"BLOCKED: filter counts differ {normalized}")
    scored = pd.read_csv(SCORED, usecols=["source", "id"], dtype="string")
    if not scored.id.is_unique:
        raise SystemExit("BLOCKED: scored IDs are not unique")
    excluded = pd.read_csv(FILTERS / "structure_excluded.csv")
    if not excluded.id.is_unique or not excluded.source.eq("ChEMBL").all() or excluded.reason.isna().any():
        raise ValueError("Unexpected structure exclusion records")
    links = {}
    for source, passed in pass_ids.items():
        downstream = set(scored.loc[scored.source.eq(source), "id"])
        if not downstream <= passed:
            raise SystemExit(f"BLOCKED: {source} scored ID did not pass property filters")
        if passed - downstream != set(excluded.loc[excluded.source.eq(source), "id"]):
            raise ValueError("Structure exclusion IDs do not explain the gap")
        links[source] = {
            "filter_pass": len(passed), "saved_activity_predictions": len(downstream),
            "structure_excluded_before_activity_inference": len(passed - downstream),
        }
    if links != {
        "ChEMBL": {
            "filter_pass": 168_503, "saved_activity_predictions": 158_299,
            "structure_excluded_before_activity_inference": 10_204,
        },
        "REINVENT": {
            "filter_pass": 322, "saved_activity_predictions": 322,
            "structure_excluded_before_activity_inference": 0,
        },
    }:
        raise SystemExit(f"BLOCKED: downstream linkage changed {links}")
    result = {
        "schema_version": 1, "status": "pass", "rows": rows,
        "first_outcome_counts": normalized, "downstream_linkage": links,
        "structure_exclusions": excluded.reason.value_counts().to_dict(),
        "criteria": provenance["config"]["filter_thresholds"],
        "input_hashes": {
            "filter_flags.csv.gz": digest(flags),
            "structure_excluded.csv": digest(FILTERS / "structure_excluded.csv"),
            "source_provenance.json": digest(provenance_path),
            "scored_predictions.csv.gz": digest(SCORED),
        },
        "reproducibility_boundary": (
            "Replays every stored ADMET/property threshold decision for all rows. "
            "ADMET model inference and the later RDKit structure standardization are "
            "represented by source hashes and survivor-ID linkage rather than rerun."
        ),
    }
    summary = FILTERS / "summary.json"
    summary.write_bytes((json.dumps(result, indent=2) + "\n").encode())
    print(json.dumps({
        "status": "pass", "rows": rows, "counts": normalized,
        "downstream_linkage": links,
    }))


if __name__ == "__main__":
    main()
