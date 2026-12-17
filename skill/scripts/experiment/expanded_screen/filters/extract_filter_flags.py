#!/usr/bin/env python3
"""Extract a compact, deterministic filter-replay table from ADMET predictions."""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path

import numpy as np
import pandas as pd


PROPERTIES = (
    "molecular_weight", "logP", "hydrogen_bond_acceptors",
    "hydrogen_bond_donors", "tpsa", "PAINS_alert", "BRENK_alert",
    "NIH_alert", "Solubility_AqSolDB", "AMES", "hERG", "DILI",
    "HIA_Hou", "PAMPA_NCATS", "Caco2_Wang", "CYP3A4_Veith",
    "CYP2D6_Veith",
)
BITS = {
    "status_failed": 0, "missing": 1, "mw": 2, "logP": 3, "HBA": 4,
    "HBD": 5, "TPSA": 6, "logS": 7, "AMES": 8, "hERG": 9, "DILI": 10,
}


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def masks(frame: pd.DataFrame, cfg: dict) -> np.ndarray:
    mask = np.zeros(len(frame), dtype=np.uint16)
    conditions = {
        "status_failed": frame.status.ne("ok"),
        "missing": ~np.isfinite(frame[list(PROPERTIES)].to_numpy(float)).all(axis=1),
        "mw": ~frame.molecular_weight.between(*cfg["mw"]),
        "logP": ~frame.logP.between(*cfg["logP"]),
        "HBA": frame.hydrogen_bond_acceptors.gt(cfg["hba_max"]),
        "HBD": frame.hydrogen_bond_donors.gt(cfg["hbd_max"]),
        "TPSA": frame.tpsa.gt(cfg["tpsa_max"]),
        "logS": frame.Solubility_AqSolDB.lt(cfg["logS_min"]),
        "AMES": frame.AMES.ge(cfg["ames_max_exclusive"]),
        "hERG": frame.hERG.ge(cfg["herg_max_exclusive"]),
        "DILI": frame.DILI.ge(cfg["dili_max_exclusive"]),
    }
    for name, condition in conditions.items():
        mask |= np.asarray(condition, dtype=np.uint16) << BITS[name]
    return mask


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--chembl", required=True, type=Path)
    parser.add_argument("--reinvent", required=True, type=Path)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--expected-chembl-sha256")
    parser.add_argument("--expected-reinvent-sha256")
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    sources = [
        ("ChEMBL", args.chembl, "chembl_id", args.expected_chembl_sha256),
        ("REINVENT", args.reinvent, "generated_id", args.expected_reinvent_sha256),
    ]
    source_records = []
    for label, path, _, expected in sources:
        actual = digest(path)
        if expected and actual.lower() != expected.lower():
            raise SystemExit(f"Source hash mismatch: {label}")
        source_records.append({
            "source": label, "bytes": path.stat().st_size, "sha256": actual,
        })
    output = args.output_dir / "filter_flags.csv.gz"
    row_count = 0
    with output.open("wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw,
                           compresslevel=9, mtime=0) as compressed:
            with io.TextIOWrapper(compressed, encoding="utf-8", newline="") as text:
                writer = csv.writer(text, lineterminator="\n")
                writer.writerow(["source", "row_id", "id", "filter_mask"])
                usecols = ["row_id", "status", *PROPERTIES]
                for label, path, id_column, _ in sources:
                    for frame in pd.read_csv(
                        path, usecols=[id_column, *usecols], chunksize=50_000
                    ):
                        values = masks(frame, cfg)
                        row_count += len(frame)
                        writer.writerows(zip(
                            [label] * len(frame), frame.row_id,
                            frame[id_column], values,
                        ))
    provenance = {
        "schema_version": 1,
        "sources": source_records,
        "config": {
            "path": args.config.name, "sha256": digest(args.config),
            "filter_thresholds": {
                key: cfg[key] for key in (
                    "mw", "logP", "hba_max", "hbd_max", "tpsa_max",
                    "logS_min", "ames_max_exclusive", "herg_max_exclusive",
                    "dili_max_exclusive",
                )
            },
        },
        "bit_definitions": BITS,
        "extractor": {
            "path": "skill/scripts/experiment/expanded_screen/filters/extract_filter_flags.py",
            "sha256": digest(Path(__file__)),
        },
        "output": {
            "path": output.name, "bytes": output.stat().st_size,
            "sha256": digest(output),
            "rows": row_count,
        },
        "command_template": (
            "python skill/scripts/experiment/expanded_screen/filters/extract_filter_flags.py "
            "--chembl <predictions.csv> --reinvent <predictions.csv> "
            "--config experiment/expanded_screen/filters/config.json "
            "--output-dir experiment/expanded_screen/filters"
        ),
    }
    (args.output_dir / "source_provenance.json").write_text(
        json.dumps(provenance, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(provenance["output"]))


if __name__ == "__main__":
    main()

