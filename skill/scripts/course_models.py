#!/usr/bin/env python3
"""Build the compact course-required model input/output inventory."""

from __future__ import annotations

import argparse
import csv
import io
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "experiment/model_inventory/summary.json"
OUTPUT = ROOT / "experiment/model_inventory/course_models.csv"
FIELDS = ("id", "model_version", "training", "input", "output_direction", "source")


def load_models() -> dict[str, dict]:
    payload = json.loads(SOURCE.read_text(encoding="utf-8"))
    return {entry["model"]: entry for entry in payload["models"]}


def software_version(model: dict, key: str, prefix: str = "") -> str:
    value = model["software"][key]
    return f"{prefix}{value}"


def build_rows(models: dict[str, dict]) -> list[dict[str, str]]:
    required = {
        "AttentiveFP ensemble",
        "ECFP ExtraTrees",
        "Frozen ChemBERTa + Ridge",
        "Chemprop D-MPNN",
        "ADMET-AI",
        "GNINA",
        "REINVENT4",
    }
    missing = sorted(required - models.keys())
    if missing:
        raise ValueError(f"model_inventory/summary.json missing models: {missing}")

    attentive = models["AttentiveFP ensemble"]
    extra = models["ECFP ExtraTrees"]
    chemberta = models["Frozen ChemBERTa + Ridge"]
    chemprop = models["Chemprop D-MPNN"]
    admet = models["ADMET-AI"]
    gnina = models["GNINA"]
    reinvent = models["REINVENT4"]

    return [
        {
            "id": attentive["model"],
            "model_version": software_version(attentive, "dgllife", "AttentiveFP · dgllife "),
            "training": "human DHODH IC50→pIC50, 3 seeds",
            "input": "isomeric SMILES→분자 graph",
            "output_direction": "평균 pIC50↑",
            "source": "experiment/model_inventory/summary.json; experiment/models/gnn_config.json",
        },
        {
            "id": extra["model"],
            "model_version": software_version(extra, "scikit-learn", "ECFP ExtraTrees · scikit-learn "),
            "training": "동일 DHODH pIC50 split",
            "input": "Morgan ECFP fingerprint",
            "output_direction": "예측 pIC50↑",
            "source": "experiment/model_inventory/summary.json; experiment/research_analysis/baseline_metrics.json",
        },
        {
            "id": chemberta["model"],
            "model_version": chemberta["software"]["checkpoint_name"].split("/")[-1] + " + Ridge",
            "training": "encoder 고정, DHODH pIC50",
            "input": "tokenized SMILES",
            "output_direction": "pIC50↑, 비교 전용",
            "source": "experiment/model_inventory/summary.json; experiment/research_analysis/chemberta_metrics.json",
        },
        {
            "id": chemprop["model"],
            "model_version": software_version(chemprop, "chemprop", "Chemprop D-MPNN "),
            "training": "DHODH pIC50, early stopping",
            "input": "SMILES→directed graph",
            "output_direction": "pIC50↑, 비교 전용",
            "source": "experiment/model_inventory/summary.json; experiment/research_analysis/chemprop_metrics.json",
        },
        {
            "id": admet["model"],
            "model_version": software_version(admet, "admet_ai", "ADMET-AI "),
            "training": "ADMET endpoint별 사전학습",
            "input": "RDKit isomeric SMILES",
            "output_direction": "logS↑, 독성 점수↓, 그 외 endpoint별",
            "source": "experiment/model_inventory/summary.json; experiment/admet/run_metadata.json; experiment/admet/endpoint_metadata.csv",
        },
        {
            "id": gnina["model"],
            "model_version": f"GNINA sha256:{gnina['software']['container_digest'].split('sha256:', 1)[1][:12]}…",
            "training": "결합 자세·친화도 사전학습",
            "input": "receptor·box·3D ligand",
            "output_direction": "CNNscore↑, CNNaffinity↑",
            "source": "experiment/model_inventory/summary.json; experiment/docking_controls/metadata.json",
        },
        {
            "id": reinvent["model"],
            "model_version": software_version(reinvent, "mol2mol_version", "REINVENT4 "),
            "training": "PubChem·Mol2Mol prior",
            "input": "prior 또는 lead SMILES",
            "output_direction": "SMILES 생성 후 별도 평가",
            "source": "experiment/model_inventory/summary.json; experiment/generated/generation_plan.json; experiment/generated/seeded/environment.json",
        },
    ]


def render(rows: list[dict[str, str]]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="verify the committed CSV")
    args = parser.parse_args()
    expected = render(build_rows(load_models()))
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8-sig") != expected:
            raise SystemExit(f"stale or missing {OUTPUT.relative_to(ROOT)}")
        print(f"verified {OUTPUT.relative_to(ROOT)}")
        return 0
    OUTPUT.write_text(expected, encoding="utf-8", newline="")
    print(f"wrote {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
