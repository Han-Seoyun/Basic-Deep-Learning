"""Enumerate unspecified stereoisomers and quantify activity-prediction sensitivity.

This is a post-selection diagnostic. It does not replace the frozen screening
predictions and it does not claim experimental stereoselectivity.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from rdkit import Chem
from rdkit.Chem import rdFingerprintGenerator
from rdkit.Chem.EnumerateStereoisomers import EnumerateStereoisomers, StereoEnumerationOptions
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

ROOT = Path(__file__).resolve().parents[4]
EXP = ROOT / "experiment"
OUT = EXP / "stereo_sensitivity"
INPUT = EXP / "analogue_evaluation" / "analogue_results.csv"
TRAIN = EXP / "training" / "DHODH_split.csv"
BASELINE = EXP / "models" / "ecfp_extratrees.joblib"

MAX_ISOMERS = 64
SEED = 17


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def metrics(y: np.ndarray, pred: np.ndarray) -> dict:
    return {
        "n": int(len(y)),
        "MAE": float(mean_absolute_error(y, pred)),
        "RMSE": float(np.sqrt(mean_squared_error(y, pred))),
        "R2": float(r2_score(y, pred)),
    }


def enumerate_rows(source: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    variants = []
    compounds = []
    options = StereoEnumerationOptions(
        onlyUnassigned=True, unique=True, maxIsomers=MAX_ISOMERS, rand=None
    )
    for row in source.itertuples(index=False):
        mol = Chem.MolFromSmiles(row.smiles)
        unspecified = [x for x in Chem.FindPotentialStereo(mol) if str(x.specified) == "Unspecified"]
        if not unspecified:
            continue
        enumerated = sorted({
            Chem.MolToSmiles(x, isomericSmiles=True)
            for x in EnumerateStereoisomers(mol, options=options)
        })
        theoretical = 2 ** len(unspecified)
        truncated = theoretical > MAX_ISOMERS
        compounds.append({
            "id": row.id,
            "input_smiles": row.smiles,
            "unspecified_elements": len(unspecified),
            "theoretical_upper_bound": theoretical,
            "enumerated_isomers": len(enumerated),
            "enumeration_truncated": truncated,
            "exploratory_hit": bool(row.exploratory_hit),
        })
        for number, smiles in enumerate(enumerated, 1):
            variants.append({
                "id": row.id,
                "variant": number,
                "isomeric_smiles": smiles,
                "input_smiles": row.smiles,
                "exploratory_hit": bool(row.exploratory_hit),
            })
    return pd.DataFrame(variants), pd.DataFrame(compounds)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    source = pd.read_csv(INPUT)
    variants, compounds = enumerate_rows(source)
    if len(compounds) != 129:
        raise ValueError(f"Expected 129 unspecified-stereo analogues, found {len(compounds)}")

    split = pd.read_csv(TRAIN)
    mols = [Chem.MolFromSmiles(x) for x in split.canonical_smiles]
    chiral_fp = rdFingerprintGenerator.GetMorganGenerator(
        radius=2, fpSize=2048, includeChirality=True
    )
    X = np.stack([chiral_fp.GetFingerprintAsNumPy(m) for m in mols])
    y = split.pIC50.to_numpy()
    train_idx = np.flatnonzero(split.split.eq("train"))
    validation_idx = np.flatnonzero(split.split.eq("validation"))
    test_idx = np.flatnonzero(split.split.eq("test"))
    chiral_model = ExtraTreesRegressor(
        n_estimators=300,
        min_samples_leaf=2,
        max_features=0.5,
        random_state=SEED,
        n_jobs=1,
    )
    chiral_model.fit(X[train_idx], y[train_idx])
    validation_pred = chiral_model.predict(X[validation_idx])
    test_pred = chiral_model.predict(X[test_idx])

    variant_mols = [Chem.MolFromSmiles(x) for x in variants.isomeric_smiles]
    X_chiral = np.stack([chiral_fp.GetFingerprintAsNumPy(m) for m in variant_mols])
    variants["chiral_ecfp_extratrees_pIC50"] = chiral_model.predict(X_chiral)

    achiral_fp = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048)
    X_achiral = np.stack([achiral_fp.GetFingerprintAsNumPy(m) for m in variant_mols])
    # Every enumerated variant of one input has an identical achiral fingerprint.
    # Therefore the frozen achiral model must reproduce the already saved input
    # prediction. This avoids cross-version unpickling of the archived estimator.
    variants["frozen_achiral_extratrees_pIC50"] = variants.id.map(
        source.set_index("id").ecfp_extratrees_pIC50
    )
    for compound_id, indexes in variants.groupby("id").groups.items():
        if np.unique(X_achiral[list(indexes)], axis=0).shape[0] != 1:
            raise AssertionError(f"Achiral fingerprint changed within {compound_id}")

    model_hashes = {BASELINE.relative_to(ROOT).as_posix(): digest(BASELINE)}
    for seed in (17, 29, 43):
        path = EXP / "models" / f"attentivefp_seed{seed}.pt"
        model_hashes[path.relative_to(ROOT).as_posix()] = digest(path)

    ranges = variants.groupby("id").agg(
        enumerated_isomers=("variant", "size"),
        chiral_min=("chiral_ecfp_extratrees_pIC50", "min"),
        chiral_max=("chiral_ecfp_extratrees_pIC50", "max"),
        frozen_et_min=("frozen_achiral_extratrees_pIC50", "min"),
        frozen_et_max=("frozen_achiral_extratrees_pIC50", "max"),
    ).reset_index()
    ranges["chiral_range"] = ranges.chiral_max - ranges.chiral_min
    ranges["frozen_et_range"] = ranges.frozen_et_max - ranges.frozen_et_min
    ranges = compounds.merge(ranges, on=["id", "enumerated_isomers"], validate="1:1")
    threshold = variants.assign(active=lambda z: z.chiral_ecfp_extratrees_pIC50 >= 6).groupby("id").active.agg(["min", "max"])
    ranges["chiral_threshold_6_changes"] = ranges.id.map((threshold["min"] != threshold["max"]).to_dict())

    variants.to_csv(OUT / "stereoisomer_predictions.csv", index=False, encoding="utf-8-sig")
    ranges.to_csv(OUT / "compound_sensitivity.csv", index=False, encoding="utf-8-sig")

    hit_ranges = ranges[ranges.exploratory_hit]
    # Empirical check of the saved AttentiveFP results: compare generated inputs
    # that have the same non-isomeric connectivity but distinct isomeric SMILES.
    observed = source.copy()
    observed["connectivity"] = observed.smiles.map(
        lambda s: Chem.MolToSmiles(Chem.MolFromSmiles(s), isomericSmiles=False)
    )
    observed_groups = observed.groupby("connectivity").filter(
        lambda z: z.smiles.nunique() > 1
    ).groupby("connectivity")
    observed_gnn_ranges = observed_groups.gnn_pIC50_mean.agg(lambda z: float(z.max() - z.min()))

    summary = {
        "scope": "Post-selection computational sensitivity analysis of the 262 Mol2Mol analogues; it does not alter the frozen screen or establish experimental stereoselectivity.",
        "analogue_population": 262,
        "analogues_with_unspecified_stereo": int(len(ranges)),
        "enumerated_stereoisomers": int(len(variants)),
        "enumeration_cap_per_compound": MAX_ISOMERS,
        "compounds_truncated_at_cap": int(ranges.enumeration_truncated.sum()),
        "maximum_theoretical_upper_bound": int(ranges.theoretical_upper_bound.max()),
        "frozen_model_stereo_test": {
            "AttentiveFP_observed_same_connectivity_groups": int(len(observed_gnn_ranges)),
            "AttentiveFP_observed_groups_with_nonzero_range_gt_1e-8": int((observed_gnn_ranges > 1e-8).sum()),
            "AttentiveFP_observed_median_range_pIC50": float(observed_gnn_ranges.median()),
            "AttentiveFP_observed_maximum_range_pIC50": float(observed_gnn_ranges.max()),
            "achiral_ExtraTrees_compounds_with_nonzero_range_gt_1e-8": int((ranges.frozen_et_range > 1e-8).sum()),
            "interpretation": "The frozen achiral ExtraTrees input fingerprint was invariant across every enumerated stereoisomer. Saved AttentiveFP predictions differed in observed same-connectivity groups, showing that its graph representation can respond to represented stereochemistry; exhaustive AttentiveFP re-inference was unavailable in this run.",
        },
        "chirality_aware_ExtraTrees": {
            "training_rows": int(len(train_idx)),
            "validation": metrics(y[validation_idx], validation_pred),
            "test": metrics(y[test_idx], test_pred),
            "compounds_with_range_gt_0_1_pIC50": int((ranges.chiral_range > 0.1).sum()),
            "compounds_crossing_pIC50_6": int(ranges.chiral_threshold_6_changes.sum()),
            "compound_ids_crossing_pIC50_6": ranges.loc[
                ranges.chiral_threshold_6_changes, "id"
            ].tolist(),
            "median_within_compound_range_pIC50": float(ranges.chiral_range.median()),
            "maximum_within_compound_range_pIC50": float(ranges.chiral_range.max()),
            "priority_7_with_unspecified_stereo": int(hit_ranges.shape[0]),
            "priority_7_crossing_pIC50_6": int(hit_ranges.chiral_threshold_6_changes.sum()),
        },
        "interpretation": [
            "Unspecified stereochemistry was quantified in 129 of 262 analogues and explicitly enumerated before rescoring.",
            "The chirality-aware model is a diagnostic refit on the same scaffold split, not an independently validated replacement for the frozen screening models.",
            "Predicted isomer ranges identify compounds for stereochemical follow-up; no enzymatic, cellular, or clinical stereoselectivity was measured.",
        ],
        "input_sha256": {
            INPUT.relative_to(ROOT).as_posix(): digest(INPUT),
            TRAIN.relative_to(ROOT).as_posix(): digest(TRAIN),
        },
        "model_sha256": model_hashes,
        "output_sha256": {
            name: digest(OUT / name)
            for name in [
                "stereoisomer_predictions.csv",
                "compound_sensitivity.csv",
            ]
        },
    }
    (OUT / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
