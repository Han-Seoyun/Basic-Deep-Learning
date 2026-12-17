#!/usr/bin/env python3
"""Recalculate report-critical facts from the frozen experiment outputs.

The returned object is intentionally compact and contains no project paths so it
can be embedded in a Solar request.  Saved summaries are treated as assertions,
not as the source of calculated counts.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
from rdkit import Chem


def _load_json(path: Path) -> Any:
    return json.loads(path.read_bytes())


def _require(actual: Any, expected: Any, label: str) -> None:
    if actual != expected:
        raise ValueError(f"Source fact mismatch for {label}: calculated {actual!r}, recorded {expected!r}")


def activity_eligible(attentivefp: float, extra_trees: float) -> bool:
    """Return the exact two-model activity gate used by the stored replay."""
    return min(attentivefp, extra_trees) >= 6.0 and abs(attentivefp - extra_trees) <= 1.5


def _model_facts(root: Path) -> dict[str, Any]:
    training = _load_json(root / "experiment/training/metrics.json")
    chemberta = _load_json(root / "experiment/research_analysis/chemberta_metrics.json")
    chemprop = _load_json(root / "experiment/research_analysis/chemprop_metrics.json")
    raw = {
        "AttentiveFP": training["ensemble"]["test"],
        "ECFP_ExtraTrees": training["ECFP_ExtraTrees"]["test"],
        "ChemBERTa_Ridge": chemberta["metrics"]["test"],
        "Chemprop_D_MPNN": chemprop,
    }

    def metric(source: dict[str, Any], upper: str, lower: str) -> float:
        return float(source[upper] if upper in source else source[lower])

    result = {
        name: {
            "test_n": int(values["n"]),
            "RMSE": metric(values, "RMSE", "rmse"),
            "R2": metric(values, "R2", "r2"),
            "Spearman": metric(values, "Spearman", "spearman"),
        }
        for name, values in raw.items()
    }
    if {v["test_n"] for v in result.values()} != {253}:
        raise ValueError("All four model comparisons must use the same 253-compound test set")
    extra, attentive = result["ECFP_ExtraTrees"], result["AttentiveFP"]
    if not (extra["RMSE"] < attentive["RMSE"] and extra["R2"] > attentive["R2"]):
        raise ValueError("Expected ExtraTrees to have lower RMSE and higher R2 than AttentiveFP")
    return {
        "test_split": "scaffold-disjoint",
        "models": result,
        "comparison_direction": "ExtraTrees has lower RMSE and higher R2 than AttentiveFP",
    }


def _screening_facts(root: Path) -> dict[str, Any]:
    scored = pd.read_csv(root / "experiment/expanded_screen/inputs/scored_predictions.csv.gz")
    mask = (
        scored["gnn_pIC50_mean"].ge(6.0)
        & scored["ecfp_extratrees_pIC50"].ge(6.0)
        & scored["gnn_pIC50_mean"].sub(scored["ecfp_extratrees_pIC50"]).abs().le(1.5)
    )
    eligible = scored.loc[mask]
    by_source = {str(k): int(v) for k, v in eligible.groupby("source").size().items()}
    _require(len(scored), 158621, "saved activity predictions")
    _require(len(eligible), 2596, "two-model activity gate")
    _require(by_source, {"ChEMBL": 2592, "REINVENT": 4}, "activity gate by source")

    pareto = pd.read_csv(root / "experiment/research_analysis/pareto_scenarios.csv")
    fronts = {
        "activity": int(pareto["front_activity"].sum()),
        "activity_docking": int(pareto["front_activity_docking"].sum()),
        "activity_admet": int(pareto["front_activity_admet"].sum()),
        "six_objective_pareto_set": int(pareto["front_activity_docking_admet"].sum()),
    }
    domain = pareto["nearest_train_tanimoto"].ge(0.40) & pareto["model_gap"].le(1.5)
    _require(domain.equals(pareto["domain_and_agreement"]), True, "similarity and model agreement")
    final_mask = pareto["front_activity_docking_admet"] & domain
    final_ids = sorted(pareto.loc[final_mask, "id"].astype(str).tolist())
    replay = _load_json(root / "experiment/expanded_screen/outputs/replay_summary.json")
    _require(fronts["six_objective_pareto_set"], replay["front_counts"]["activity_docking_admet"],
             "six-objective Pareto set")
    _require(final_ids, replay["final_priority_ids"], "final priority IDs")
    _require(len(pareto), replay["ranking"]["retained_parents"], "retained parent compounds")

    filters = _load_json(root / "experiment/expanded_screen/filters/summary.json")
    status = _load_json(root / "experiment/raw/chembl_status.json")
    generated = _load_json(root / "experiment/generated/diversity_summary.json")
    passed = {k: int(v["pass"]) for k, v in filters["first_outcome_counts"].items()}
    _require(passed, {"ChEMBL": 168503, "REINVENT": 322}, "expanded filter survivors")
    _require((int(status["disinct_compounds"]), filters["rows"], generated["requested"],
              generated["rdkit_valid_rows"], generated["unique_valid_structures"]),
             (2921148, 2899766, 2000, 1947, 1947), "catalog and generated denominators")
    _require((len(pareto), fronts["six_objective_pareto_set"], final_ids),
             (2507, 433, ["CHEMBL4931814"]), "frozen selection")
    return {
        "filter_pass": passed,
        "chembl_catalog_unique_compounds": int(status["disinct_compounds"]),
        "chembl_processed_rows": int(filters["rows"] - generated["rdkit_valid_rows"]),
        "chembl_prediction_success_rows": int(filters["rows"] - generated["rdkit_valid_rows"]
                                              - filters["first_outcome_counts"]["ChEMBL"]["failed_input"]),
        "chembl_prediction_failed_rows": int(filters["first_outcome_counts"]["ChEMBL"]["failed_input"]),
        "expanded_input_rows": int(filters["rows"]),
        "activity_prediction_rows": int(len(scored)),
        "activity_gate": {
            "rule": "AttentiveFP pIC50 >= 6 AND ExtraTrees pIC50 >= 6 AND absolute model gap <= 1.5",
            "retained": int(len(eligible)),
            "by_source": by_source,
        },
        "structure_preparation_parents": int(replay["structure_verified_parents"]),
        "docked_states": {
            "input": int(replay["ranking"]["input_states"]),
            "valid": int(replay["ranking"]["valid_states"]),
            "invalid": int(replay["ranking"]["invalid_states"]),
        },
        "pareto_input_parents": int(len(pareto)),
        "pareto_sets": fronts,
        "final_priority_after_similarity_and_agreement": final_ids,
        "posebusters_all_22_pass": int(replay["pose_qc"]["all_22_pass"]),
    }


def _candidate_facts(root: Path) -> dict[str, Any]:
    candidates = pd.read_csv(root / "experiment/research_analysis/candidate_three_models.csv")
    rows = candidates.loc[candidates["id"].eq("CHEMBL4931814")]
    if len(rows) != 1:
        raise ValueError("Expected exactly one CHEMBL4931814 candidate row")
    row = rows.iloc[0]
    smiles = str(row["canonical_smiles"])
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        raise ValueError("RDKit could not parse the final candidate SMILES")
    ring_atoms = {atom for ring in mol.GetRingInfo().AtomRings() for atom in ring}
    ring_n = sum(mol.GetAtomWithIdx(i).GetSymbol() == "N" for i in ring_atoms)
    ring_o = sum(mol.GetAtomWithIdx(i).GetSymbol() == "O" for i in ring_atoms)
    stereo = Chem.FindMolChiralCenters(mol, includeUnassigned=True)
    fluorophenoxy = mol.HasSubstructMatch(Chem.MolFromSmarts("Oc1ccccc1F"))
    if (ring_n, ring_o, len(stereo), fluorophenoxy) != (3, 0, 1, True):
        raise ValueError("Final-candidate RDKit structure facts changed")
    return {
        "id": "CHEMBL4931814",
        "canonical_isomeric_SMILES": smiles,
        "predictions": {
            "AttentiveFP_pIC50": float(row["gnn_pIC50_mean"]),
            "ExtraTrees_pIC50": float(row["ecfp_extratrees_pIC50"]),
            "ChemBERTa_pIC50": float(row["chemberta_pred_pIC50"]),
            "CNNscore": float(row["best_CNNscore"]),
            "CNNaffinity": float(row["best_CNNaffinity"]),
            "logS": float(row["Solubility_AqSolDB"]),
            "AMES": float(row["AMES"]),
            "hERG": float(row["hERG"]),
            "DILI": float(row["DILI"]),
            "nearest_train_Tanimoto": float(row["nearest_train_tanimoto"]),
        },
        "RDKit_structure": {
            "stereocenters": len(stereo),
            "ring_nitrogen_atoms": ring_n,
            "ring_oxygen_atoms": ring_o,
            "fluorophenoxy_substructure": fluorophenoxy,
            "safe_description": "fluorophenoxy group, one stereocenter, and a fused nitrogen heterocycle",
            "naming_rule": "Do not infer a specific heterocycle name beyond the verified atom-level facts",
        },
    }


def _analogue_facts(root: Path) -> dict[str, Any]:
    data = pd.read_csv(root / "experiment/analogue_evaluation/analogue_results.csv")
    summary = _load_json(root / "experiment/analogue_evaluation/summary.json")

    def count(mask: pd.Series) -> dict[str, int]:
        rows = data.loc[mask]
        return {"molecules": int(len(rows)), "scaffolds": int(rows["scaffold"].nunique())}

    calculated = {
        "unique_analogues": int(len(data)),
        "scaffolds": int(data["scaffold"].nunique()),
        "activity_pass": count(data["activity_pass"]),
        "ADMET_pass": count(data["admet_pass"]),
        "joint_pass": count(data["joint_pass"]),
        "standard_docking": count(data["dock_status"].eq("standard")),
        "supplementary_docking": count(data["dock_status"].eq("supplement_original_SMILES")),
        "all_docking_available": count(data["dock_available"]),
        "excluded_from_docking": count(data["dock_status"].eq("excluded_Se_radical_no_MMFF")),
        "PoseBusters_all_22_pass": count(data["pose_pass"]),
        "six_objective_pareto_set": count(data["pareto_6"]),
        "exploratory_hits_Tanimoto_ge_0_40": count(data["exploratory_hit"]),
    }
    _require(calculated["unique_analogues"], summary["unique_smiles"], "analogue count")
    _require(calculated["scaffolds"], summary["scaffolds"], "analogue scaffold count")
    _require(calculated["standard_docking"]["molecules"], summary["dock_status"]["standard"],
             "standard docking count")
    _require(calculated["all_docking_available"], summary["counts"]["dock_available"],
             "all docking coverage")
    _require(calculated["six_objective_pareto_set"], summary["counts"]["pareto_6"],
             "analogue Pareto set")
    _require(calculated["exploratory_hits_Tanimoto_ge_0_40"], summary["counts"]["exploratory_hit"],
             "analogue exploratory hits")
    _require(calculated["standard_docking"], {"molecules": 259, "scaffolds": 103}, "standard coverage")
    _require(calculated["supplementary_docking"], {"molecules": 2, "scaffolds": 2}, "supplementary coverage")
    _require(count(data["pose_pass"] & data["dock_status"].eq("standard"))["molecules"], 254,
             "standard pose checks")
    for key, saved in [("activity_pass", "activity_pass"), ("ADMET_pass", "admet_pass"),
                       ("joint_pass", "joint_pass"), ("PoseBusters_all_22_pass", "pose_pass")]:
        _require(calculated[key], summary["counts"][saved], key)
    calculated["distinct_nonisomeric_SMILES"] = int(summary["distinct_nonisomeric_smiles"])
    calculated["singleton_scaffolds"] = int(summary["singleton_scaffolds"])
    calculated["Tanimoto_sensitivity"] = summary["similarity_sensitivity"]
    calculated["counting_rule"] = (
        "Standard docking is 259 molecules/103 scaffolds; adding 2 supplementary molecules yields "
        "261 molecules/104 scaffolds. Never label the combined count as standard docking."
    )
    return calculated


def build_facts(root: Path) -> dict[str, Any]:
    """Build and cross-check the compact fact contract for Solar."""
    root = root.resolve()
    generated = _load_json(root / "experiment/generated/diversity_summary.json")
    if generated["target_conditioned"] is not False:
        raise ValueError("The initial REINVENT run must remain unconditional prior sampling")
    return {
        "fact_contract": "Values below are calculated or cross-checked from frozen experiment outputs",
        "model_evaluation": _model_facts(root),
        "screening": _screening_facts(root),
        "initial_REINVENT_prior": {
            "requested": int(generated["requested"]),
            "valid_unique": int(generated["unique_valid_structures"]),
            "Murcko_scaffolds": int(generated["murcko_scaffolds"]),
            "generation_mode": "unconditional prior sampling",
        },
        "final_candidate": _candidate_facts(root),
        "post_selection_Mol2Mol": _analogue_facts(root),
    }


if __name__ == "__main__":
    print(json.dumps(build_facts(Path.cwd()), ensure_ascii=False, indent=2))
