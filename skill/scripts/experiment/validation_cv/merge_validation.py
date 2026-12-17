"""Merge independent validation partitions and build final audit artifacts."""
import json
import platform
import sys
import time
from pathlib import Path

import dgl
import numpy as np
import pandas as pd
import psutil
import rdkit
import sklearn
import torch

import run_validation as rv

HERE = (Path(__file__).resolve().parents[4] / "experiment" / "validation_cv")
EXPERIMENT = HERE.parent


def read_parts(suffix):
    paths = sorted((HERE / "parts").glob(f"part*_{suffix}"))
    if len(paths) != 3:
        raise ValueError(f"Expected 3 {suffix} partitions, found {len(paths)}")
    return pd.concat([pd.read_csv(path) for path in paths], ignore_index=True)


def main():
    prediction_df = read_parts("predictions.csv")
    metric_df = read_parts("metrics.csv")
    assignment_df = read_parts("assignments.csv")
    history_df = read_parts("history.csv")
    details = []
    elapsed_parts = []
    for path in sorted((HERE / "parts").glob("part*_details.json")):
        value = json.loads(path.read_text(encoding="utf-8"))
        details.extend(value["details"])
        elapsed_parts.append(value["elapsed_seconds"])
    if len(details) != 10:
        raise ValueError(f"Expected 10 completed fold tasks, found {len(details)}")

    source = EXPERIMENT / "training" / "DHODH_split.csv"
    frozen_manifest = json.loads((EXPERIMENT / "reproduction.json").read_text(encoding="utf-8"))
    expected_source_sha256 = next(
        item["sha256"] for item in frozen_manifest["files"]
        if item["path"] == "experiment/training/DHODH_split.csv"
    )
    if rv.sha256(source) != expected_source_sha256:
        raise ValueError("Frozen DHODH split hash changed")
    split = pd.read_csv(source)
    development = split[split.split.isin(["train", "validation"])]
    official_test = pd.read_csv(
        EXPERIMENT / "research_analysis" / "test_similarity_error_diagnostics.csv"
    )
    assert set(official_test.chembl_id) == set(split.loc[split.split == "test", "chembl_id"])
    for mode in ["scaffold_5fold", "assay_component_5fold"]:
        rows = prediction_df[prediction_df.validation_mode == mode]
        assert len(rows) == len(development) == rows.chembl_id.nunique()
        assert set(rows.chembl_id) == set(development.chembl_id)
        groups = assignment_df[assignment_df.validation_mode == mode]
        assert groups.groupby("chembl_id").size().eq(1).all()

    scaffold_oof = prediction_df[prediction_df.validation_mode == "scaffold_5fold"].copy()
    pareto = pd.read_csv(EXPERIMENT / "research_analysis" / "pareto_scenarios.csv")
    analogues = pd.read_csv(EXPERIMENT / "analogue_evaluation" / "analogue_results.csv")
    candidates = pd.concat([
        pareto[pareto.id.isin(["CHEMBL4931814", "CHEMBL5952135"])][
            ["id", "gnn_pIC50_mean", "ecfp_extratrees_pIC50", "nearest_train_tanimoto"]
        ].assign(candidate_set="parent_comparison"),
        analogues[analogues.exploratory_hit][
            ["id", "gnn_pIC50_mean", "ecfp_extratrees_pIC50", "nearest_train_tanimoto"]
        ].assign(candidate_set="mol2mol_exploratory"),
    ], ignore_index=True)
    applicability, candidates, quantiles, thresholds = rv.build_applicability(
        scaffold_oof, official_test, candidates
    )

    aggregate = []
    for mode in prediction_df.validation_mode.unique():
        group = prediction_df[prediction_df.validation_mode == mode]
        for name, column in [("AttentiveFP ensemble", "attentivefp_mean"),
                             ("ECFP ExtraTrees", "extratrees")]:
            aggregate.append({"validation_mode": mode, "model": name,
                              **rv.metric_row(group.pIC50, group[column])})

    assignment_df.to_csv(HERE / "fold_assignments.csv", index=False, encoding="utf-8-sig")
    prediction_df.to_csv(HERE / "oof_predictions.csv", index=False, encoding="utf-8-sig")
    metric_df.to_csv(HERE / "fold_metrics.csv", index=False, encoding="utf-8-sig")
    history_df.to_csv(HERE / "learning_curves.csv", index=False, encoding="utf-8-sig")
    applicability.to_csv(HERE / "applicability_by_similarity.csv", index=False, encoding="utf-8-sig")
    candidates.to_csv(HERE / "candidate_uncertainty.csv", index=False, encoding="utf-8-sig")

    metadata = {
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "command": "three independent CV_PART workers followed by python skill/scripts/experiment/validation_cv/merge_validation.py",
        "source": "experiment/training/DHODH_split.csv",
        "source_sha256": rv.sha256(source),
        "expected_source_sha256": expected_source_sha256,
        "source_unchanged_after_run": rv.sha256(source) == expected_source_sha256,
        "development_scope": "original train + validation only; original test excluded from all CV fitting and checkpoint selection",
        "official_test_role": "coverage audit using frozen original predictions only",
        "python": sys.version, "platform": platform.platform(),
        "packages": {"torch": torch.__version__, "dgl": dgl.__version__,
                     "dgllife": __import__("dgllife").__version__,
                     "rdkit": rdkit.__version__, "numpy": np.__version__,
                     "pandas": pd.__version__, "scikit-learn": sklearn.__version__},
        "hardware": {"processor": platform.processor(), "logical_cpu": psutil.cpu_count(),
                     "memory_bytes": psutil.virtual_memory().total,
                     "torch_threads_per_worker": 2, "device": "cpu",
                     "parallel_workers": 3},
        "model_contract": {"architecture": "DGL-LifeSci AttentiveFPPredictor",
                           "num_layers": 2, "num_timesteps": 2, "graph_feat_size": 64,
                           "dropout": 0.15, "seeds": rv.MODEL_SEEDS, "batch_size": 64,
                           "max_epochs": 60, "patience": 10,
                           "baseline": "Morgan radius 2, 2048-bit ECFP + ExtraTrees 300 trees, min_samples_leaf 2, max_features 0.5"},
        "fold_details": sorted(details, key=lambda x: (x["validation_mode"], x["outer_fold"])),
        "partition_elapsed_seconds": elapsed_parts,
        "checkpoint_sha256": {path.relative_to(EXPERIMENT).as_posix(): rv.sha256(path)
                              for path in sorted((HERE / "checkpoints").glob("*.pt"))},
        "environment_recipe_sha256": {
            "validation_cv/Dockerfile": rv.sha256(HERE / "Dockerfile"),
            "validation_cv/requirements.lock.txt": rv.sha256(HERE / "requirements.lock.txt"),
        },
        "partition_sha256": {
            path.relative_to(EXPERIMENT).as_posix(): rv.sha256(path)
            for path in sorted((HERE / "parts").glob("part*"))
        },
        "merged_csv_sha256": {
            path.relative_to(EXPERIMENT).as_posix(): rv.sha256(path)
            for path in [
                HERE / "fold_assignments.csv", HERE / "oof_predictions.csv",
                HERE / "fold_metrics.csv", HERE / "learning_curves.csv",
                HERE / "applicability_by_similarity.csv",
                HERE / "candidate_uncertainty.csv",
            ]
        },
    }
    summary = {
        "development_n": len(development), "official_test_n": len(official_test),
        "development_scaffolds": int(development.scaffold.nunique()),
        "development_assay_components": int(rv.assay_components(development.assay_ids).nunique()),
        "aggregate_metrics": aggregate, "conformal_90": quantiles,
        "support_thresholds_from_scaffold_oof": thresholds,
        "interpretation": [
            "Outer-fold predictions are untouched by fitting and checkpoint selection.",
            "Inner validation is group-disjoint and selects AttentiveFP checkpoints; both models fit the same inner-training rows.",
            "Assay components join assays connected through multi-assay molecules, preventing an assay bridge across folds.",
            "The 90% intervals are finite-sample absolute-residual intervals calibrated on scaffold OOF predictions; they quantify empirical model error, not experimental or clinical uncertainty.",
            "Similarity categories are empirical support strata based on OOF quantiles, not validated applicability-domain boundaries.",
        ],
    }
    (HERE / "run_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    (HERE / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(aggregate, indent=2), flush=True)
    print("checkpoints", len(metadata["checkpoint_sha256"]), flush=True)


if __name__ == "__main__":
    main()
