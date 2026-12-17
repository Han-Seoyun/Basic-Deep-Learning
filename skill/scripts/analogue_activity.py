"""Score the seeded DHODH analogues with the frozen project activity models."""
from __future__ import annotations

import hashlib
import importlib.metadata
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import torch
from rdkit import Chem, DataStructs, rdBase
from rdkit.Chem import rdFingerprintGenerator

ROOT = Path(__file__).resolve().parents[2]
MODEL_SCRIPTS = ROOT / "skill" / "scripts" / "deep"
sys.path.insert(0, str(MODEL_SCRIPTS))
from train_gnn import graph, model, predict  # noqa: E402

INPUT = ROOT / "experiment" / "generated" / "seeded" / "analogues.csv"
PARENT_INPUT = ROOT / "experiment" / "generated" / "seeded" / "parent.smi"
OUT = ROOT / "experiment" / "analogue_evaluation" / "activity"
TRAINING = ROOT / "experiment" / "training" / "DHODH_split.csv"
CONFIG = ROOT / "experiment" / "models" / "gnn_config.json"
BASELINE = ROOT / "experiment" / "models" / "ecfp_extratrees.joblib"
PARENT_ID = "CHEMBL4931814"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    source = pd.read_csv(INPUT)
    if len(source) != 262 or source["smiles"].nunique() != 262:
        raise ValueError("Expected exactly 262 unique analogue SMILES")

    parent_smiles = PARENT_INPUT.read_text(encoding="utf-8").strip()
    rows = source[["first_raw_row", "smiles", "scaffold", "parent_tanimoto"]].copy()
    rows.insert(0, "compound_id", [f"ANALOGUE_{i:03d}" for i in range(1, len(rows) + 1)])
    parent = pd.DataFrame([{
        "compound_id": PARENT_ID,
        "first_raw_row": 0,
        "smiles": parent_smiles,
        "scaffold": "",
        "parent_tanimoto": 1.0,
    }])
    rows = pd.concat([parent, rows], ignore_index=True)

    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    train = pd.read_csv(TRAINING)
    train = train.loc[train["split"] == "train"]
    fpgen = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048)
    train_fps = [fpgen.GetFingerprint(Chem.MolFromSmiles(s)) for s in train["canonical_smiles"]]

    graphs, fingerprints, similarities, canonical = [], [], [], []
    failures = []
    keep = []
    for idx, row in rows.iterrows():
        try:
            mol = Chem.MolFromSmiles(row.smiles)
            if mol is None:
                raise ValueError("RDKit parse failure")
            g = graph(row.smiles)
            if g is None or g.num_edges() == 0:
                raise ValueError("empty graph")
            fp = fpgen.GetFingerprint(mol)
            canonical.append(Chem.MolToSmiles(mol, isomericSmiles=True))
            graphs.append(g)
            fingerprints.append(fpgen.GetFingerprintAsNumPy(mol))
            similarities.append(max(DataStructs.BulkTanimotoSimilarity(fp, train_fps)))
            keep.append(idx)
        except Exception as exc:
            failures.append({"compound_id": row.compound_id, "smiles": row.smiles, "error": repr(exc)})

    scored = rows.loc[keep].copy().reset_index(drop=True)
    scored["canonical_smiles"] = canonical
    model_predictions = []
    model_hashes = {}
    for seed in cfg["seeds"]:
        path = ROOT / "experiment" / "models" / f"attentivefp_seed{seed}.pt"
        network = model()
        network.load_state_dict(torch.load(path, map_location="cpu", weights_only=True))
        network.eval()
        model_predictions.append(predict(network, graphs) * cfg["label_sd_train"] + cfg["label_mean_train"])
        model_hashes[path.relative_to(ROOT).as_posix()] = sha256(path)
    predictions = np.stack(model_predictions)
    scored["gnn_pIC50_mean"] = predictions.mean(axis=0)
    scored["gnn_seed_sd"] = predictions.std(axis=0)
    baseline = joblib.load(BASELINE)
    scored["ecfp_extratrees_pIC50"] = baseline.predict(np.stack(fingerprints))
    scored["nearest_train_tanimoto"] = similarities
    scored["gnn_extratrees_abs_gap"] = (
        scored["gnn_pIC50_mean"] - scored["ecfp_extratrees_pIC50"]
    ).abs()
    scored["is_parent"] = scored["compound_id"].eq(PARENT_ID)
    scored.to_csv(OUT / "activity.csv", index=False)
    (OUT / "failures.json").write_text(json.dumps(failures, indent=2), encoding="utf-8")

    parent_result = scored.loc[scored["is_parent"]].iloc[0]
    expected = {
        "gnn_pIC50_mean": 6.541109085083008,
        "ecfp_extratrees_pIC50": 6.494665405161445,
        "nearest_train_tanimoto": 0.4054054054054054,
    }
    parent_deltas = {key: float(parent_result[key] - value) for key, value in expected.items()}
    if any(abs(value) > 1e-6 for value in parent_deltas.values()):
        raise ValueError(f"Parent control differs from saved result: {parent_deltas}")

    model_hashes[BASELINE.relative_to(ROOT).as_posix()] = sha256(BASELINE)
    provenance = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "command": "python skill/scripts/analogue_activity.py",
        "input_rows": 262,
        "control_rows": 1,
        "scored_rows": int(len(scored)),
        "failed_rows": len(failures),
        "input_sha256": {
            INPUT.relative_to(ROOT).as_posix(): sha256(INPUT),
            PARENT_INPUT.relative_to(ROOT).as_posix(): sha256(PARENT_INPUT),
            TRAINING.relative_to(ROOT).as_posix(): sha256(TRAINING),
            CONFIG.relative_to(ROOT).as_posix(): sha256(CONFIG),
        },
        "model_sha256": model_hashes,
        "output_sha256": sha256(OUT / "activity.csv"),
        "parent_control_expected": expected,
        "parent_control_observed": {key: float(parent_result[key]) for key in expected},
        "parent_control_deltas": parent_deltas,
        "nearest_training_similarity": "maximum Morgan radius-2 2048-bit Tanimoto to training split",
        "environment": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "torch": torch.__version__,
            "dgl": importlib.metadata.version("dgl"),
            "dgllife": importlib.metadata.version("dgllife"),
            "rdkit": rdBase.rdkitVersion,
            "scikit_learn": importlib.metadata.version("scikit-learn"),
            "joblib": joblib.__version__,
        },
    }
    (OUT / "provenance.json").write_text(
        json.dumps(provenance, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    summary = {
        "analogues_scored": int((~scored["is_parent"]).sum()),
        "parent_controls": int(scored["is_parent"].sum()),
        "failures": len(failures),
        "gnn_pIC50_ge_6": int((scored.loc[~scored["is_parent"], "gnn_pIC50_mean"] >= 6).sum()),
        "extratrees_pIC50_ge_6": int((scored.loc[~scored["is_parent"], "ecfp_extratrees_pIC50"] >= 6).sum()),
        "both_pIC50_ge_6_gap_le_1_5": int((
            (scored.loc[~scored["is_parent"], "gnn_pIC50_mean"] >= 6)
            & (scored.loc[~scored["is_parent"], "ecfp_extratrees_pIC50"] >= 6)
            & (scored.loc[~scored["is_parent"], "gnn_extratrees_abs_gap"] <= 1.5)
        ).sum()),
        "unique_input_scaffolds": int(source["scaffold"].nunique()),
        "note": "Predictions are model outputs, not experimental activity measurements.",
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
