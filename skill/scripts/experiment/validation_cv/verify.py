"""Offline integrity and split-contract checks for validation_cv outputs."""
import hashlib
import json
from pathlib import Path

import pandas as pd

HERE = (Path(__file__).resolve().parents[4] / "experiment" / "validation_cv")
EXPERIMENT = HERE.parent


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    metadata = json.loads((HERE / "run_metadata.json").read_text(encoding="utf-8"))
    summary = json.loads((HERE / "summary.json").read_text(encoding="utf-8"))
    source = EXPERIMENT / "training" / "DHODH_split.csv"
    assert digest(source) == metadata["expected_source_sha256"]
    for section in ["checkpoint_sha256", "environment_recipe_sha256",
                    "partition_sha256", "merged_csv_sha256"]:
        for relative, expected in metadata[section].items():
            path = EXPERIMENT / relative
            assert path.is_file() and digest(path) == expected, relative
    assert len(metadata["checkpoint_sha256"]) == 30

    assignments = pd.read_csv(HERE / "fold_assignments.csv")
    predictions = pd.read_csv(HERE / "oof_predictions.csv")
    split = pd.read_csv(source)
    development_ids = set(split.loc[split.split.isin(["train", "validation"]), "chembl_id"])
    for mode in ["scaffold_5fold", "assay_component_5fold"]:
        assigned = assignments[assignments.validation_mode == mode]
        predicted = predictions[predictions.validation_mode == mode]
        assert len(assigned) == len(predicted) == summary["development_n"] == 1396
        assert set(assigned.chembl_id) == set(predicted.chembl_id) == development_ids
        assert assigned.chembl_id.is_unique and predicted.chembl_id.is_unique
        assert assigned.groupby("group").outer_fold.nunique().eq(1).all()
        assert assigned.outer_fold.nunique() == 5
        assert predicted[["attentivefp_mean", "extratrees",
                          "nearest_inner_train_tanimoto"]].notna().all().all()
    candidates = pd.read_csv(HERE / "candidate_uncertainty.csv")
    assert len(candidates) == 9 and candidates.id.nunique() == 9
    assert candidates.support_category.eq("limited_support").all()
    assert summary["official_test_n"] == 253
    assert len(summary["aggregate_metrics"]) == 4
    print("validation_cv verification passed: 30 checkpoints, 2 x 1396 OOF rows, 9 candidates")


if __name__ == "__main__":
    main()
