#!/usr/bin/env python3
"""Recalculate report-critical facts from the frozen experiment outputs.

The compact evidence uses repository-relative source paths for traceability.
Saved summaries are treated as assertions,
not as the source of calculated counts.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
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
        "filter_criteria": {
            "MW": [float(filters["criteria"]["mw"][0]), float(filters["criteria"]["mw"][1])],
            "logP": [float(filters["criteria"]["logP"][0]), float(filters["criteria"]["logP"][1])],
            "HBA_max": int(filters["criteria"]["hba_max"]),
            "HBD_max": int(filters["criteria"]["hbd_max"]),
            "TPSA_max": float(filters["criteria"]["tpsa_max"]),
            "logS_min": float(filters["criteria"]["logS_min"]),
            "AMES_max_exclusive": float(filters["criteria"]["ames_max_exclusive"]),
            "hERG_max_exclusive": float(filters["criteria"]["herg_max_exclusive"]),
            "DILI_max_exclusive": float(filters["criteria"]["dili_max_exclusive"]),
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


DECISION_INPUTS = {
    "admet": "experiment/expanded_screen/outputs/selected_for_structure_preparation.csv",
    "parent": "experiment/generated/seeded/parent.smi",
    "analogues": "experiment/generated/seeded/analogues.csv",
    "generated_summary": "experiment/generated/seeded/summary.json",
    "pareto": "experiment/expanded_screen/outputs/pareto_scenarios.csv",
    "order": "experiment/robustness/order.csv",
    "stereo": "experiment/stereo_sensitivity/compound_sensitivity.csv",
    "deltas": "experiment/candidate_context/analogue_deltas.csv",
    "observations": "experiment/training/DHODH_accepted_measurements.csv",
    "candidate_models": "experiment/research_analysis/candidate_three_models.csv",
    "candidate_properties": "experiment/candidate_context/admet.csv",
    "model_inventory": "experiment/model_inventory/model_inventory.csv",
    "benchmark": "experiment/benchmark/benchmark.csv",
    "matched_generation": "experiment/robustness/diversity.csv",
    "analogue_results": "experiment/analogue_evaluation/analogue_results.csv",
    "filter_summary": "experiment/expanded_screen/filters/summary.json",
}


def _dominators(data: pd.DataFrame, candidate_id: str) -> pd.DataFrame:
    """Return rows that dominate one candidate under the frozen six objectives."""
    objectives = [
        ("gnn_pIC50_mean", 1.0),
        ("best_CNNaffinity", 1.0),
        ("Solubility_AqSolDB", 1.0),
        ("AMES", -1.0),
        ("hERG", -1.0),
        ("DILI", -1.0),
    ]
    rows = data.loc[data["id"].astype(str).eq(candidate_id)]
    if len(rows) != 1:
        raise ValueError(f"Expected exactly one Pareto row for {candidate_id}")
    columns = [name for name, _ in objectives]
    signs = np.asarray([sign for _, sign in objectives], dtype=float)
    values = data[columns].to_numpy(dtype=float) * signs
    target = rows.iloc[0][columns].to_numpy(dtype=float) * signs
    dominated_by = np.all(values >= target, axis=1) & np.any(values > target, axis=1)
    return data.loc[dominated_by]


def _decision_evidence(root: Path) -> dict[str, Any]:
    """Calculate the small evidence bundle needed to explain the final decision."""
    from rdkit.Chem.Scaffolds import MurckoScaffold
    parent = (root / DECISION_INPUTS["parent"]).read_text(encoding="utf-8").strip()
    core = MurckoScaffold.MurckoScaffoldSmiles(smiles=parent, includeChirality=False)
    structures = pd.read_csv(root / DECISION_INPUTS["analogues"], keep_default_na=False)
    scaffold = structures["scaffold"]
    scaffold_units = {
        "distinct_nonempty_scaffold_types": int(scaffold[scaffold.ne("")].nunique()),
        "molecules_sharing_parent_scaffold": int(scaffold.eq(core).sum()),
        "singleton_scaffold_types": int(scaffold[scaffold.ne("")].value_counts().eq(1).sum()),
        "median_parent_Tanimoto": float(structures["parent_tanimoto"].median()),
    }
    generated = _load_json(root / DECISION_INPUTS["generated_summary"])
    _require(scaffold_units["distinct_nonempty_scaffold_types"], generated["distinct_nonempty_scaffolds"], "scaffold types")
    _require(scaffold_units["molecules_sharing_parent_scaffold"], generated["same_scaffold"], "parent scaffold molecules")
    selected = pd.read_csv(root / DECISION_INPUTS["admet"])
    model_rows = pd.read_csv(root / DECISION_INPUTS["candidate_models"])
    property_rows = pd.read_csv(root / DECISION_INPUTS["candidate_properties"])
    candidate_ids = ["CHEMBL4931814", "CHEMBL5952135"]
    candidates = selected.loc[selected["id"].astype(str).isin(candidate_ids)].copy()
    if sorted(candidates["id"].astype(str)) != sorted(candidate_ids):
        raise ValueError("The priority and alternative candidates must each occur once in the selected table")
    candidate_comparison = {}
    for row in candidates.set_index("id").loc[candidate_ids].itertuples():
        model = model_rows.loc[model_rows["id"].astype(str).eq(str(row.Index))]
        properties = property_rows.loc[property_rows["id"].astype(str).eq(str(row.Index))]
        if len(model) != 1 or len(properties) != 1:
            raise ValueError(f"Expected one candidate-model and property row for {row.Index}")
        model, properties = model.iloc[0], properties.iloc[0]
        for selected_value, model_value, label in [
            (row.gnn_pIC50_mean, model["gnn_pIC50_mean"], "AttentiveFP"),
            (row.ecfp_extratrees_pIC50, model["ecfp_extratrees_pIC50"], "ExtraTrees"),
            (row.Solubility_AqSolDB, model["Solubility_AqSolDB"], "logS"),
            (row.AMES, model["AMES"], "AMES"),
            (row.hERG, model["hERG"], "hERG"),
            (row.DILI, model["DILI"], "DILI"),
        ]:
            if not np.isclose(float(selected_value), float(model_value), rtol=0, atol=1e-6):
                raise ValueError(f"Candidate {row.Index} {label} differs across registered sources")
        candidate_comparison[str(row.Index)] = {
            "logP": float(properties["logP"]),
            "AttentiveFP_pIC50": float(model["gnn_pIC50_mean"]),
            "ExtraTrees_pIC50": float(model["ecfp_extratrees_pIC50"]),
            "ChemBERTa_pIC50": float(model["chemberta_pred_pIC50"]),
            "activity_model_gap": float(model["model_gap"]),
            "CNNscore": float(model["best_CNNscore"]),
            "CNNaffinity": float(model["best_CNNaffinity"]),
            "logS": float(model["Solubility_AqSolDB"]),
            "AMES": float(model["AMES"]),
            "hERG": float(model["hERG"]),
            "DILI": float(model["DILI"]),
            "PAMPA_NCATS": float(row.PAMPA_NCATS),
            "CYP3A4_inhibition_score": float(row.CYP3A4_Veith),
            "CYP2D6_inhibition_score": float(row.CYP2D6_Veith),
            "role": "PAMPA and CYP scores only are auxiliary predictions, not initial selection gates",
        }

    inventory = pd.read_csv(root / DECISION_INPUTS["model_inventory"])
    model_roles = {
        str(name): str(group["decision_role"].iloc[0])
        for name, group in inventory.groupby("model", sort=False)
    }
    benchmark = pd.read_csv(root / DECISION_INPUTS["benchmark"])
    resource_inference_seconds = {
        str(device): {
            str(row.model): float(row.inference_median_seconds)
            for row in group.itertuples(index=False)
        }
        for device, group in benchmark.groupby("device", sort=True)
    }

    pareto = pd.read_csv(root / DECISION_INPUTS["pareto"])
    order = pd.read_csv(root / DECISION_INPUTS["order"])
    initial_order = order.loc[order["scope"].eq("initial")].copy()
    pareto_candidates: dict[str, Any] = {}
    for candidate_id in candidate_ids:
        row = pareto.loc[pareto["id"].astype(str).eq(candidate_id)]
        if len(row) != 1:
            raise ValueError(f"Expected exactly one screening row for {candidate_id}")
        dominators = _dominators(pareto, candidate_id)
        pareto_candidates[candidate_id] = {
            "dominating_compounds": int(len(dominators)),
            "dominators_on_first_front": int(dominators["front_activity_docking_admet"].sum()),
            "max_dominator_similarity": (
                float(dominators["nearest_train_tanimoto"].max()) if len(dominators) else None
            ),
            "nearest_train_Tanimoto": float(row.iloc[0]["nearest_train_tanimoto"]),
            "passes_similarity_cutoff": bool(row.iloc[0]["nearest_train_tanimoto"] >= 0.40),
        }

    # Check each reported cause against the saved membership, before rounding.
    for candidate_id, info in pareto_candidates.items():
        on_front = pareto.loc[pareto["id"].eq(candidate_id), "front_activity_docking_admet"].item()
        _require(bool(on_front), info["dominating_compounds"] == 0, "Pareto membership "+candidate_id)
    pareto_then_similarity = {}
    similarity_then_pareto = {}
    for row in initial_order.itertuples(index=False):
        after_ids = [] if pd.isna(row.after_ids) else str(row.after_ids).split("|")
        reverse_ids = [] if pd.isna(row.reverse_ids) else str(row.reverse_ids).split("|")
        pareto_then_similarity[str(row.activity)] = {
            "retained": int(row.after),
            "winner_ids": after_ids,
        }
        similarity_then_pareto[str(row.activity)] = {
            "retained": int(row.reverse),
            "includes_priority": candidate_ids[0] in reverse_ids,
            "includes_alternative": candidate_ids[1] in reverse_ids,
        }

    stereo = pd.read_csv(root / DECISION_INPUTS["stereo"])

    def threshold_summary(minimum: str, maximum: str) -> dict[str, int]:
        return {
            "any_isomer_above_6": int(stereo[maximum].gt(6.0).sum()),
            "all_isomers_above_6": int(stereo[minimum].gt(6.0).sum()),
            "threshold_crossings": int((stereo[minimum].lt(6.0) & stereo[maximum].ge(6.0)).sum()),
        }

    priority_unspecified = {}
    for analogue_id in stereo.loc[stereo["exploratory_hit"], "id"]:
        row = stereo.loc[stereo["id"].eq(analogue_id)]
        if len(row) != 1:
            raise ValueError(f"Expected one stereochemistry row for {analogue_id}")
        minimum = float(row.iloc[0]["frozen_gnn_min"])
        maximum = float(row.iloc[0]["frozen_gnn_max"])
        priority_unspecified[analogue_id] = {
            "AttentiveFP_min": minimum,
            "AttentiveFP_max": maximum,
            "crosses_6": minimum < 6.0 <= maximum,
        }

    deltas = pd.read_csv(root / DECISION_INPUTS["deltas"])
    directions = {
        "AttentiveFP": ("gnn_pIC50_mean", 1.0),
        "CNNaffinity": ("best_CNNaffinity", 1.0),
        "logS": ("Solubility_AqSolDB", 1.0),
        "AMES": ("AMES", -1.0),
        "hERG": ("hERG", -1.0),
        "DILI": ("DILI", -1.0),
    }
    improved_counts = {
        label: int((deltas[column] * sign > 0).sum())
        for label, (column, sign) in directions.items()
    }
    all_six = np.logical_and.reduce([
        deltas[column].to_numpy(dtype=float) * sign > 0
        for column, sign in directions.values()
    ])
    example = deltas.loc[deltas["id"].eq("M2M_0023")]
    if len(example) != 1:
        raise ValueError("Expected one M2M_0023 analogue delta row")
    example_row = example.iloc[0]

    original_generation = _load_json(root / DECISION_INPUTS["generated_summary"])
    matched = pd.read_csv(root / DECISION_INPUTS["matched_generation"])
    if set(matched["method"]) != {"mol2mol", "prior"}:
        raise ValueError("Matched generation comparison must contain prior and mol2mol")
    matched_summary = {}
    for method, group in matched.groupby("method", sort=True):
        matched_summary[str(method)] = {
            "mean_valid": float(group["valid"].mean()),
            "mean_unique_including_parent": float(group["unique"].mean()),
            "mean_unique_nonparent": float(group["unique_nonparent"].mean()),
            "mean_IntDiv": float(group["IntDiv"].mean()),
            "mean_parent_similarity": float(group["parent_similarity"].mean()),
        }
    generation_sets = {
        "evaluated_original_seeded_Mol2Mol": {
            "seeds": [int(original_generation["seed"])],
            "requested": int(original_generation["requested"]),
            "valid": int(original_generation["valid"]),
            "exact_parent_rows": int(original_generation["exact_parent_rows"]),
            "unique_nonparent": int(original_generation["unique_nonparent"]),
            "scaffolds": int(original_generation["distinct_nonempty_scaffolds"]),
            "use": (f'{int(original_generation["unique_nonparent"])} unique non-parent structures '
                    'used for activity, docking and ADMET evaluation'),
        },
        "matched_generation_comparison": {
            "seeds": sorted(int(seed) for seed in matched["seed"].unique()),
            "requested_per_seed": int(matched["requested"].unique().item()),
            **matched_summary,
            "use": "separate matched-sampling comparison of generation behavior",
        },
    }

    analogue_results = pd.read_csv(root / DECISION_INPUTS["analogue_results"], keep_default_na=False)
    final_hits = analogue_results.loc[analogue_results["exploratory_hit"].eq(True)].copy()
    analogue_summary = _load_json(root / "experiment/analogue_evaluation/summary.json")
    _require(len(final_hits), int(analogue_summary["counts"]["exploratory_hit"]["molecules"]),
             "exploratory analogue structure units")
    final_analogue_structure_units = {
        "molecules": int(len(final_hits)),
        "nonisomeric_connectivities": int(final_hits["connectivity"].nunique()),
        "scaffolds": int(final_hits["scaffold"].nunique()),
        "unspecified_stereo_ids": sorted(final_hits.loc[final_hits["unspecified_stereo"].eq(True), "id"].tolist()),
        "same_connectivity_as_parent_ids": sorted(
            final_hits.loc[final_hits["same_connectivity_as_parent"].eq(True), "id"].tolist()),
        "connectivity_groups": sorted(
            [sorted(group["id"].tolist()) for _, group in final_hits.groupby("connectivity")],
            key=lambda ids: ids[0]),
    }

    observations = pd.read_csv(root / DECISION_INPUTS["observations"])
    reference_ids = {"CHEMBL38434": "brequinar", "CHEMBL973": "teriflunomide"}
    observed_pIC50 = {}
    for chembl_id, name in reference_ids.items():
        values = observations.loc[observations["chembl_id"].eq(chembl_id), "pIC50"]
        if values.empty:
            raise ValueError(f"No accepted pIC50 observations for {chembl_id}")
        observed_pIC50[chembl_id] = {
            "name": name,
            "n": int(len(values)),
            "min": float(values.min()),
            "median": float(values.median()),
            "max": float(values.max()),
            "scale": "observed pIC50",
        }

    return {
        "sources": DECISION_INPUTS,
        "candidate_comparison": candidate_comparison,
        "model_roles": model_roles,
        "resource_inference_seconds": resource_inference_seconds,
        "scaffold_units": scaffold_units,
        # Direction in the original model score, never a clinical risk difference.
        "primary_minus_alternative_ADMET": {
            k: candidate_comparison[candidate_ids[0]][k] - candidate_comparison[candidate_ids[1]][k]
            for k in ("PAMPA_NCATS", "CYP3A4_inhibition_score", "CYP2D6_inhibition_score")
        },
        "pareto_explanation": {
            "population": int(len(pareto)),
            "similarity_cutoff": 0.40,
            "candidates": pareto_candidates,
            "pareto_then_similarity": pareto_then_similarity,
            "similarity_then_pareto": similarity_then_pareto,
        },
        "stereo_sensitivity": {
            "AttentiveFP": threshold_summary("frozen_gnn_min", "frozen_gnn_max"),
            "chiral_ExtraTrees": threshold_summary("chiral_min", "chiral_max"),
            "priority_unspecified": priority_unspecified,
            "counting_rule": "threshold_crossings are not counts of compounds above pIC50 6",
        },
        "analogue_tradeoffs": {
            "evaluated": int(len(deltas)),
            "improved_counts": improved_counts,
            "improved_all_six": int(all_six.sum()),
            "example_M2M_0023_delta": {
                "AttentiveFP_pIC50": float(example_row["gnn_pIC50_mean"]),
                "logS": float(example_row["Solubility_AqSolDB"]),
                "DILI": float(example_row["DILI"]),
            },
        },
        "generation_sets": generation_sets,
        "final_analogue_structure_units": final_analogue_structure_units,
        "reference_observed_pIC50": observed_pIC50,
    }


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
        "decision_evidence": _decision_evidence(root),
    }


if __name__ == "__main__":
    print(json.dumps(build_facts(Path.cwd()), ensure_ascii=False, indent=2))
