#!/usr/bin/env python3
"""Replay the final DHODH selection from compact, saved predictions.

This is intentionally inference-free.  It verifies the portable handoff from
saved molecular-property/activity predictions through library selection,
structure-state eligibility, GNINA parent aggregation, invalid-state removal,
Pareto analysis, pose-QC accounting, and the final exploratory priority.
"""
from __future__ import annotations

import hashlib
import json
import platform
import sys
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "experiment" / "expanded_screen"
INPUTS = BASE / "inputs"
EXPECTED = BASE / "expected"
OUTPUTS = BASE / "outputs"
REQUIRED_INPUTS = (
    "config.json", "scored_predictions.csv.gz", "verified_parents.csv",
    "verified_states.csv", "state_scores.csv", "phase1_integrity.json",
    "posebusters_representatives.csv", "parents_without_verified_state.csv",
)
SCENARIOS = {
    "activity": ["gnn_pIC50_mean"],
    "activity_docking": ["gnn_pIC50_mean", "best_CNNaffinity"],
    "activity_admet": [
        "gnn_pIC50_mean", "Solubility_AqSolDB", "AMES", "hERG", "DILI"
    ],
    "activity_docking_admet": [
        "gnn_pIC50_mean", "best_CNNaffinity", "Solubility_AqSolDB",
        "AMES", "hERG", "DILI",
    ],
}
MINIMIZE = {"AMES", "hERG", "DILI"}


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def select_library(scored: pd.DataFrame, cfg: dict) -> tuple[pd.DataFrame, dict]:
    require(scored["id"].is_unique, "Saved prediction IDs are not unique")
    numeric = [
        "Solubility_AqSolDB", "AMES", "hERG", "DILI", "gnn_pIC50_mean",
        "gnn_seed_sd", "ecfp_extratrees_pIC50", "nearest_train_tanimoto",
    ]
    require(np.isfinite(scored[numeric].to_numpy(float)).all(), "Nonfinite saved predictions")
    df = scored.copy()
    df["min_model_pIC50"] = df[["gnn_pIC50_mean", "ecfp_extratrees_pIC50"]].min(axis=1)
    df["model_gap"] = (df.gnn_pIC50_mean - df.ecfp_extratrees_pIC50).abs()
    df["activity_decision"] = np.select(
        [
            df.min_model_pIC50.lt(cfg["model_min_pIC50"]),
            df.model_gap.gt(cfg["max_model_gap"]),
        ],
        ["either_model_below_6", "model_gap_above_1.5"],
        default="eligible",
    )
    counts = df.groupby(["source", "activity_decision"]).size().to_dict()
    chosen = df.query("activity_decision == 'eligible'").copy()
    chosen["near_training"] = chosen.nearest_train_tanimoto.ge(0.4)
    chosen["low_structural_alerts"] = chosen[
        ["PAINS_alert", "BRENK_alert", "NIH_alert"]
    ].max(axis=1).eq(0)
    chosen["solubility_margin"] = chosen.Solubility_AqSolDB.ge(-4)
    chosen["activity_band"] = np.floor(chosen.min_model_pIC50 * 2) / 2
    chosen = chosen.sort_values(
        [
            "near_training", "activity_band", "low_structural_alerts",
            "solubility_margin", "model_gap", "min_model_pIC50", "id",
        ],
        ascending=[False, False, False, False, True, False, True],
    )
    chosen["within_scaffold"] = chosen.groupby("scaffold").cumcount() + 1
    chosen["round"] = (chosen.within_scaffold - 1) // 2
    chosen = chosen.sort_values("round", kind="stable").reset_index(drop=True)
    chosen["rank"] = chosen.index + 1
    return chosen.head(cfg["prepare_n"]), {
        f"{source}:{reason}": int(value)
        for (source, reason), value in sorted(counts.items())
    }


def aggregate_gnina(parents: pd.DataFrame, states: pd.DataFrame,
                    scores: pd.DataFrame, invalid: set[str]) -> tuple[pd.DataFrame, dict]:
    require(parents.id.is_unique, "Verified parent IDs are not unique")
    require(states.state_id.is_unique and scores.state_id.is_unique, "State IDs are not unique")
    require(set(states.state_id) == set(scores.state_id), "Verified/GNINA state coverage differs")
    require(set(states.id) == set(parents.id), "Verified states contain unknown parents")
    merged = states.merge(scores, on=["state_id", "state_smiles", "charge"], validate="one_to_one")
    require(len(merged) == len(states) and merged.id.equals(merged.parent_id),
            "State chemistry or parent assignment differs from GNINA")
    require(set(invalid) <= set(merged.state_id), "Recorded invalid state is absent")
    valid = merged.loc[~merged.state_id.isin(invalid)].copy()
    valid = valid.sort_values(["CNNscore", "state_id"], ascending=[False, True])
    best = valid.drop_duplicates("parent_id", keep="first").set_index("parent_id")
    retained = parents.loc[parents.id.isin(best.index)].copy().set_index("id")
    retained["verified_states_expected"] = states.groupby("id").size()
    retained["states_docked"] = valid.groupby("parent_id").size()
    retained["best_state_id"] = best.state_id
    retained["best_formal_charge"] = best.charge
    for target, source in [
        ("best_CNNscore", "CNNscore"), ("best_CNNaffinity", "CNNaffinity"),
        ("best_minimizedAffinity", "minimizedAffinity"), ("best_CNN_VS", "CNN_VS"),
        ("best_state_smiles", "state_smiles"),
    ]:
        retained[target] = best[source]
    columns = [
        "source", "canonical_smiles", "verified_states_expected", "states_docked",
        "best_state_id", "best_formal_charge", "best_CNNscore", "best_CNNaffinity",
        "best_minimizedAffinity", "best_CNN_VS", "best_state_smiles",
        "gnn_pIC50_mean", "ecfp_extratrees_pIC50", "Solubility_AqSolDB",
        "AMES", "hERG", "DILI",
    ]
    retained = retained[columns].reset_index()
    retained = retained.sort_values(["best_CNNscore", "id"], ascending=[False, True])
    excluded = sorted(set(parents.id) - set(retained.id))
    return retained, {
        "input_states": len(states), "invalid_states": len(invalid),
        "valid_states": len(valid), "input_parents": len(parents),
        "retained_parents": len(retained), "excluded_parents": excluded,
    }


def pareto_analysis(parents: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    result = parents.copy()
    fronts: dict[str, int] = {}
    for name, columns in SCENARIOS.items():
        sign = np.array([-1 if column in MINIMIZE else 1 for column in columns])
        values = result[columns].to_numpy(float) * sign
        front = np.ones(len(values), dtype=bool)
        for index, row in enumerate(values):
            front[index] = not np.any(
                np.all(values >= row, axis=1) & np.any(values > row, axis=1)
            )
        result["front_" + name] = front
        fronts[name] = int(front.sum())
    result["domain_flag_ge_0_4"] = result.nearest_train_tanimoto.ge(0.4)
    result["model_disagreement"] = (
        result.gnn_pIC50_mean - result.ecfp_extratrees_pIC50
    ).abs()
    result["domain_and_agreement"] = (
        result.domain_flag_ge_0_4 & result.model_disagreement.le(1.5)
    )
    full = result.front_activity_docking_admet & result.domain_and_agreement
    fronts["full_objective_front_with_domain_and_agreement"] = int(full.sum())
    priorities = result.loc[full, "id"].sort_values().tolist()
    return result, {"front_counts": fronts, "final_priority_ids": priorities}


def compare_frames(actual: pd.DataFrame, expected: pd.DataFrame,
                   key: str, columns: list[str]) -> None:
    left = actual.set_index(key).sort_index()[columns]
    right = expected.set_index(key).sort_index()[columns]
    pd.testing.assert_frame_equal(left, right, check_dtype=False, atol=1e-9, rtol=1e-9)


def main() -> None:
    for name in REQUIRED_INPUTS:
        require((INPUTS / name).is_file(), f"Missing portable input: {name}")
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    cfg = json.loads((INPUTS / "config.json").read_text(encoding="utf-8"))
    integrity = json.loads((INPUTS / "phase1_integrity.json").read_text(encoding="utf-8"))
    invalid = set(integrity["sanitize_failure_states"])
    scored = pd.read_csv(INPUTS / "scored_predictions.csv.gz")
    selected, decisions = select_library(scored, cfg)
    verified_parents = pd.read_csv(INPUTS / "verified_parents.csv")
    verified_states = pd.read_csv(INPUTS / "verified_states.csv")
    require(set(verified_parents.id) <= set(selected.id), "Verified parent outside replay selection")
    excluded = pd.read_csv(INPUTS / "parents_without_verified_state.csv")
    require(excluded.id.is_unique and excluded.reasons.notna().all() and
            set(excluded.id) == set(selected.id) - set(verified_parents.id),
            "Structure exclusion ledger differs from the missing parents")
    compare_frames(selected[selected.id.isin(verified_parents.id)], verified_parents, "id",
                   ["canonical_smiles", "gnn_pIC50_mean", "ecfp_extratrees_pIC50",
                    "nearest_train_tanimoto", "AMES", "hERG", "DILI", "Solubility_AqSolDB"])
    require(verified_parents.id.tolist() == selected[selected.id.isin(verified_parents.id)].id.tolist(),
            "Structure-preparation survivors changed relative order")
    state_scores = pd.read_csv(INPUTS / "state_scores.csv")
    ranked, ranking = aggregate_gnina(
        verified_parents, verified_states, state_scores, invalid
    )
    expected_ranked = pd.read_csv(EXPECTED / "parent_scores_valid.csv")
    rank_columns = [
        "best_state_id", "states_docked", "best_CNNscore", "best_CNNaffinity",
        "best_minimizedAffinity", "best_CNN_VS",
    ]
    compare_frames(ranked, expected_ranked, "id", rank_columns)
    # Use the saved parent predictors from the portable verified-parent handoff.
    replay = ranked.merge(
        verified_parents[["id", "gnn_seed_sd", "nearest_train_tanimoto", "model_gap"]],
        on="id", validate="one_to_one",
    )
    pareto, summary = pareto_analysis(replay)
    expected_pareto = pd.read_csv(EXPECTED / "pareto_scenarios.csv")
    pareto_columns = [
        "front_activity", "front_activity_docking", "front_activity_admet",
        "front_activity_docking_admet", "domain_flag_ge_0_4",
        "model_disagreement", "domain_and_agreement",
    ]
    compare_frames(pareto, expected_pareto, "id", pareto_columns)
    require(summary["final_priority_ids"] == ["CHEMBL4931814"],
            "Final exploratory priority changed")
    pose = pd.read_csv(INPUTS / "posebusters_representatives.csv")
    require(len(pose) == len(pareto) and set(pose.state_id) == set(pareto.best_state_id),
            "Representative pose-QC coverage differs from retained parent set")
    pose_checks = list(pose.loc[:, "mol_pred_loaded":"volume_overlap_with_waters"].columns)
    require(len(pose_checks) == 22, "Unexpected PoseBusters check schema")
    require(pose[pose_checks].dtypes.eq(bool).all(), "Missing or non-Boolean pose check")
    pose_pass = int(pose[pose_checks].all(axis=1).sum())
    require(pose_pass == 2208, "PoseBusters all-check count changed")
    summary.update(
        selected_for_structure_preparation=len(selected),
        structure_verified_parents=len(verified_parents),
        ranking=ranking, activity_decisions=decisions,
        pose_qc={"rows": len(pose), "checks": pose_checks, "all_22_pass": pose_pass},
        limitations=[
            "Saved property and activity predictions are replay inputs; neural inference is not repeated.",
            "The full ChEMBL ADMET table is represented by its hash and per-row threshold flags.",
            "Verified parent/state CSVs record structure-preparation survivors; SDF geometry generation is not repeated.",
            "GNINA scores and PoseBusters checks are computational diagnostics, not binding or efficacy evidence.",
            "Tanimoto >= 0.4 and model disagreement <= 1.5 are post-screen exploratory heuristics.",
        ],
    )
    selected.to_csv(OUTPUTS / "selected_for_structure_preparation.csv", index=False, lineterminator="\n")
    ranked.to_csv(OUTPUTS / "parent_scores_valid.csv", index=False, lineterminator="\n")
    pareto.to_csv(OUTPUTS / "pareto_scenarios.csv", index=False, lineterminator="\n")
    (OUTPUTS / "replay_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    manifest = {
        "schema_version": 1,
        "command": "python skill/scripts/replay_screen.py",
        "python": platform.python_version(),
        "packages": {"numpy": np.__version__, "pandas": pd.__version__},
        "inputs": {name: digest(INPUTS / name) for name in REQUIRED_INPUTS},
        "expected": {
            path.name: digest(path) for path in sorted(EXPECTED.glob("*")) if path.is_file()
        },
        "outputs": {
            path.name: digest(path) for path in sorted(OUTPUTS.glob("*"))
            if path.is_file() and path.name != "replay_manifest.json"
        },
        "checks": {
            "selection_order_matches_structure_handoff": True,
            "GNINA_parent_aggregation_matches": True,
            "Pareto_flags_match": True,
            "final_priority": "CHEMBL4931814",
        },
    }
    (OUTPUTS / "replay_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({
        "status": "pass", "scored_predictions": len(scored),
        "selected": len(selected), "verified_parents": len(verified_parents),
        "retained_after_invalid_state_filter": len(ranked),
        "front_counts": summary["front_counts"],
        "final_priority_ids": summary["final_priority_ids"],
        "pose_qc_all_22_pass": pose_pass,
    }, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, AssertionError) as error:
        raise SystemExit(f"BLOCKED: {error}")
