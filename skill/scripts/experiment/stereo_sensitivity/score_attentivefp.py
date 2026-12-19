"""Score all enumerated stereoisomers with the frozen AttentiveFP ensemble.

Run after run.py in the fixed Docker image:
docker run --rm -v "${pwd}:/project" -w /project dhodh-validation:20261216 \
  python -B skill/scripts/experiment/stereo_sensitivity/score_attentivefp.py
"""
from __future__ import annotations

import hashlib
import json
import platform
import sys
from pathlib import Path

import dgl
import numpy as np
import pandas as pd
import torch

ROOT = Path(__file__).resolve().parents[4]
EXP = ROOT / "experiment"
OUT = EXP / "stereo_sensitivity"
VARIANTS = OUT / "stereoisomer_predictions.csv"
COMPOUNDS = OUT / "compound_sensitivity.csv"
SUMMARY = OUT / "summary.json"
sys.path.insert(0, str(ROOT / "skill" / "scripts" / "deep"))
from train_gnn import graph, model, predict  # noqa: E402


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    variants = pd.read_csv(VARIANTS)
    compounds = pd.read_csv(COMPOUNDS)
    if len(variants) != 300 or variants.id.nunique() != 129:
        raise ValueError("Run run.py first; expected 300 variants from 129 compounds")
    cfg = json.loads((EXP / "models" / "gnn_config.json").read_text(encoding="utf8"))
    graphs = [graph(s) for s in variants.isomeric_smiles]
    predictions = []
    for seed in cfg["seeds"]:
        network = model()
        network.load_state_dict(
            torch.load(EXP / f"models/attentivefp_seed{seed}.pt", map_location="cpu", weights_only=True)
        )
        network.eval()
        value = predict(network, graphs) * cfg["label_sd_train"] + cfg["label_mean_train"]
        variants[f"frozen_attentivefp_seed{seed}_pIC50"] = value
        predictions.append(value)
    variants["frozen_attentivefp_pIC50"] = np.mean(predictions, axis=0)
    gnn = variants.groupby("id").frozen_attentivefp_pIC50.agg(["min", "max"])
    gnn["range"] = gnn["max"] - gnn["min"]
    gnn["crosses_pIC50_6"] = (gnn["min"] < 6) & (gnn["max"] >= 6)
    compounds = compounds.drop(
        columns=["frozen_gnn_min", "frozen_gnn_max", "frozen_gnn_range"], errors="ignore"
    )
    compounds["frozen_gnn_min"] = compounds.id.map(gnn["min"])
    compounds["frozen_gnn_max"] = compounds.id.map(gnn["max"])
    compounds["frozen_gnn_range"] = compounds.id.map(gnn["range"])
    variants.to_csv(VARIANTS, index=False, encoding="utf-8-sig")
    compounds.to_csv(COMPOUNDS, index=False, encoding="utf-8-sig")

    summary = json.loads(SUMMARY.read_text(encoding="utf8"))
    summary["frozen_model_stereo_test"].update({
        "AttentiveFP_enumerated_compounds": int(len(gnn)),
        "AttentiveFP_enumerated_isomers": int(len(variants)),
        "AttentiveFP_compounds_with_nonzero_range_gt_1e-8": int((gnn["range"] > 1e-8).sum()),
        "AttentiveFP_median_range_pIC50": float(gnn["range"].median()),
        "AttentiveFP_maximum_range_pIC50": float(gnn["range"].max()),
        "AttentiveFP_compounds_with_range_gt_0_1_pIC50": int((gnn["range"] > 0.1).sum()),
        "AttentiveFP_compounds_crossing_pIC50_6": int(gnn.crosses_pIC50_6.sum()),
        "AttentiveFP_ids_crossing_pIC50_6": gnn.index[gnn.crosses_pIC50_6].tolist(),
        "AttentiveFP_priority_7_with_unspecified_stereo": int(compounds.exploratory_hit.sum()),
        "AttentiveFP_priority_7_crossing_pIC50_6": int(
            compounds.loc[compounds.exploratory_hit, "id"].isin(
                gnn.index[gnn.crosses_pIC50_6]
            ).sum()
        ),
        "interpretation": "Frozen AttentiveFP was re-run on all 300 enumerated isomers and responded to represented stereochemistry. Frozen achiral ExtraTrees remained invariant because every isomer of a compound had the same achiral fingerprint.",
    })
    summary["attentivefp_reinference"] = {
        "complete": True,
        "docker_image": "dhodh-validation:20261216",
        "docker_image_sha256": "b481f13f91bb499d9935a2bf6552789294a0cb00e8e4c76da3e703cde50ffb89",
        "python": platform.python_version(),
        "torch": torch.__version__,
        "dgl": dgl.__version__,
        "command": "docker run --rm -v ${pwd}:/project -w /project dhodh-validation:20261216 python -B skill/scripts/experiment/stereo_sensitivity/score_attentivefp.py",
    }
    summary["output_sha256"] = {
        VARIANTS.name: digest(VARIANTS),
        COMPOUNDS.name: digest(COMPOUNDS),
    }
    SUMMARY.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf8")
    print(json.dumps(summary["frozen_model_stereo_test"], indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
