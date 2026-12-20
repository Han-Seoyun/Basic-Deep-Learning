#!/usr/bin/env python3
"""Build a compact source map for every report-registered figure and table."""
from __future__ import annotations

import csv
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = "experiment/selection_trace/course_sources.json"


def _item(path: str, columns: list[str], code: str) -> dict:
    return {"sources": [{"path": path, "columns": columns}], "generator": code}


FIGURE_SPECS = {
    "experiment/figures/dhodh/01_models.png": _item(
        "experiment/research_analysis/test_similarity_error_diagnostics.csv",
        ["chembl_id", "split", "pIC50", "gnn_mean", "ecfp_extratrees",
         "chemberta_pred_pIC50", "chemprop_pred_pIC50"], "skill/scripts/figures.py"),
    "experiment/figures/dhodh/02_selection.png": _item(
        "experiment/research_analysis/pareto_scenarios.csv",
        ["id", "gnn_pIC50_mean", "best_CNNaffinity", "Solubility_AqSolDB", "AMES",
         "hERG", "DILI", "nearest_train_tanimoto", "ecfp_extratrees_pIC50",
         "front_activity", "front_activity_docking", "front_activity_admet",
         "front_activity_docking_admet", "domain_and_agreement"], "skill/scripts/figures.py"),
    "experiment/figures/dhodh/03_candidates.png": {
        "sources": [
            {"path": "experiment/research_analysis/pareto_scenarios.csv",
             "columns": ["id", "best_state_id", "best_CNNscore", "best_CNNaffinity",
                         "nearest_train_tanimoto", "gnn_pIC50_mean", "ecfp_extratrees_pIC50"]},
            {"path": "experiment/research_analysis/candidate_three_models.csv",
             "columns": ["id", "chemberta_pred_pIC50"]},
            {"path": "experiment/research_analysis/posebusters_representatives.csv",
             "columns": ["state_id", "mol_pred_loaded", "mol_cond_loaded", "sanitization",
                         "inchi_convertible", "all_atoms_connected", "no_radicals", "bond_lengths",
                         "bond_angles", "internal_steric_clash", "aromatic_ring_flatness",
                         "non-aromatic_ring_non-flatness", "double_bond_flatness", "internal_energy",
                         "protein-ligand_maximum_distance", "minimum_distance_to_protein",
                         "minimum_distance_to_organic_cofactors", "minimum_distance_to_inorganic_cofactors",
                         "minimum_distance_to_waters", "volume_overlap_with_protein",
                         "volume_overlap_with_organic_cofactors", "volume_overlap_with_inorganic_cofactors",
                         "volume_overlap_with_waters"]}],
        "generator": "skill/scripts/figures.py"},
    "experiment/figures/dhodh/04_structure.png": _item(
        "experiment/research_analysis/pareto_scenarios.csv",
        ["id", "source", "canonical_smiles", "Solubility_AqSolDB", "AMES", "hERG", "DILI"],
        "skill/scripts/figures.py"),
    "experiment/analogue_evaluation/01_activity_admet.png": _item(
        "experiment/analogue_evaluation/analogue_results.csv",
        ["gnn_pIC50_mean", "ecfp_extratrees_pIC50", "activity_pass", "admet_pass", "joint_pass"],
        "skill/scripts/analogue_figures.py"),
    "experiment/analogue_evaluation/02_docking_scaffolds.png": {
        "sources": [
            {"path": "experiment/analogue_evaluation/analogue_results.csv",
             "columns": ["dock_available", "dock_status", "supplementary", "pose_pass", "joint_pass",
                         "gnn_pIC50_mean", "best_CNNaffinity", "scaffold_id"]},
            {"path": "experiment/analogue_evaluation/scaffold_summary.csv",
             "columns": ["scaffold_id", "n", "joint_pass_n"]},
            {"path": "experiment/expanded_screen/expected/pareto_scenarios.csv",
             "columns": ["id", "gnn_pIC50_mean", "best_CNNaffinity"]}],
        "generator": "skill/scripts/analogue_figures.py"},
    "experiment/validation_figures/group_validation.png": _item(
        "experiment/validation_cv/oof_predictions.csv",
        ["validation_mode", "outer_fold", "pIC50", "attentivefp_mean", "extratrees"],
        "skill/scripts/validation_figures.py"),
    "experiment/validation_figures/domain_validation.png": {
        "sources": [
            {"path": "experiment/validation_cv/oof_predictions.csv",
             "columns": ["validation_mode", "nearest_inner_train_tanimoto", "pIC50", "attentivefp_mean", "extratrees"]},
            {"path": "experiment/validation_cv/candidate_uncertainty.csv",
             "columns": ["id", "gnn_pIC50_mean", "ecfp_extratrees_pIC50",
                         "attentivefp_global_q90", "extratrees_global_q90"]},
            {"path": "experiment/research_analysis/test_similarity_error_diagnostics.csv",
             "columns": ["nearest_train"]}],
        "generator": "skill/scripts/validation_figures.py"},
    "experiment/validation_figures/resource_profile.png": _item(
        "experiment/benchmark/benchmark.csv",
        ["model", "device", "inference_median_seconds", "peak_rss_mib", "peak_cuda_allocated_mib"],
        "skill/scripts/validation_figures.py"),
    "experiment/validation_figures/objective_order.png": {
        "sources": [
            {"path": "experiment/robustness/threshold.csv", "columns": ["scope", "activity", "threshold", "retained"]},
            {"path": "experiment/robustness/order.csv", "columns": ["scope", "activity", "domain_first", "reverse"]},
            {"path": "experiment/research_analysis/pareto_scenarios.csv", "columns": ["front_activity_docking_admet", "nearest_train_tanimoto"]},
            {"path": "experiment/analogue_evaluation/analogue_results.csv", "columns": ["pareto_6", "nearest_train_tanimoto"]}],
        "generator": "skill/scripts/validation_figures.py"},
    "experiment/validation_figures/candidate_pair.png": _item(
        "experiment/robustness/candidates.csv",
        ["id", "canonical_smiles", "gnn_pIC50_mean", "ecfp_extratrees_pIC50",
         "best_CNNaffinity", "Solubility_AqSolDB", "DILI"], "skill/scripts/validation_figures.py"),
    "experiment/validation_figures/matched_sampling.png": _item(
        "experiment/robustness/diversity.csv",
        ["method", "seed", "unique_nonparent", "ring_scaffolds", "IntDiv", "parent_similarity"],
        "skill/scripts/validation_figures.py"),
    "experiment/validation_figures/docking_controls.png": _item(
        "experiment/docking_controls/control_scores.csv", ["pIC50", "CNNscore", "CNNaffinity"],
        "skill/scripts/validation_figures.py"),
    "experiment/ranking_study/holdout_enrichment.png": _item(
        "experiment/research_analysis/test_similarity_error_diagnostics.csv",
        ["chembl_id", "split", "pIC50", "gnn_mean", "ecfp_extratrees",
         "chemberta_pred_pIC50", "chemprop_pred_pIC50", "gnn_seed17", "gnn_seed29", "gnn_seed43"],
        "skill/scripts/ranking_study.py"),
    "experiment/aml_public/dhodh_dependency.png": _item(
        "experiment/aml_public/dhodh_depmap22q2.csv",
        ["depmap_id", "lineage", "primary_disease", "dependency", "comparison_group"],
        "skill/scripts/experiment/aml_public/analyze.py"),
    "experiment/candidate_context/matched_comparison.png": {
        "sources": [
            {"path": "experiment/candidate_context/comparison.csv", "columns": ["id", "name", "AttentiveFP", "ExtraTrees", "CNNscore", "CNNaffinity", "Solubility_AqSolDB", "AMES", "hERG", "DILI"]},
            {"path": "experiment/candidate_context/analogue_deltas.csv", "columns": ["id", "gnn_pIC50_mean", "Solubility_AqSolDB", "DILI", "strictly_better"]}],
        "generator": "skill/scripts/experiment/candidate_context/figure.py"},
    "experiment/selectivity/cross_target_predictions.png": {
        "sources": [
            {"path": "experiment/selectivity/candidate_cross_target_predictions.csv", "columns": ["candidate_id", "target", "predicted_pIC50", "nearest_target_training_tanimoto", "structural_support_ge_0_40"]},
            {"path": "experiment/selectivity/scaffold_5fold_metrics.csv", "columns": ["target", "n", "RMSE"]}],
        "generator": "skill/scripts/experiment/selectivity/run.py"},
}


TABLE_SPECS = {
    "initial": {"sources": [
                    {"path":"experiment/selection_trace/course_trace.json",
                     "columns":["candidate_trace.stages","failures_and_exclusions.gnina_sanitization","failures_and_exclusions.input_failure_messages"]},
                    {"path":"experiment/selection_trace/trace.csv",
                     "columns":["stage","unit","input","failed","retained","excluded","candidate_status"]},
                    {"path":"experiment/generated/diversity_summary.json",
                     "columns":["requested","unique_valid_structures"]},{"path": "experiment/expanded_screen/filters/summary.json", "columns": ["rows", "criteria", "first_outcome_counts"]},
                             {"path": "experiment/expanded_screen/outputs/replay_summary.json", "columns": ["structure_verified_parents", "ranking", "front_counts", "final_priority_ids"]}],
                "generator": "skill/scripts/deep/submission_checks.py:evidence_tables"},
    "followup": _item("experiment/analogue_evaluation/analogue_results.csv",
                      ["smiles", "scaffold", "activity_pass", "admet_pass", "joint_pass", "dock_status", "dock_available", "pose_pass", "pareto_6", "exploratory_hit"],
                      "skill/scripts/deep/submission_checks.py:evidence_tables"),
    "oof": _item("experiment/validation_cv/oof_predictions.csv",
                 ["validation_mode", "outer_fold", "pIC50", "attentivefp_mean", "extratrees"], "skill/scripts/deep/submission_checks.py:validation_contract"),
    "candidates": _item("experiment/validation_figures/evidence.json", ["research.candidates"], "skill/scripts/deep/science_guard.py:contract"),
    "order": _item("experiment/robustness/order.csv", ["scope", "activity", "pareto", "after", "domain_first", "reverse"], "skill/scripts/deep/science_guard.py:contract"),
    "ablation": _item("experiment/validation_figures/evidence.json", ["research.ablation.gates"], "skill/scripts/deep/science_guard.py:contract"),
    "controls": _item("experiment/validation_figures/evidence.json", ["diagnostics.docking_scores"], "skill/scripts/deep/science_guard.py:contract"),
    "adme": _item("experiment/expanded_screen/outputs/selected_for_structure_preparation.csv",
                  ["id", "PAMPA_NCATS", "CYP3A4_Veith", "CYP2D6_Veith"], "skill/scripts/deep/submission_checks.py:adme_table"),
    "model_card": _item("experiment/model_inventory/course_models.csv",
                        ["model_version", "training", "input", "output_direction"], "skill/scripts/course_models.py"),
}


def _header(path: Path) -> set[str]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return set(next(csv.reader(stream)))


def _validate_sources(mapping: dict) -> None:
    for name in ("figures", "tables"):
        group = mapping[name]
        for spec in group.values():
            code = str(spec["generator"]).split(":", 1)[0]
            if not (ROOT / code).is_file():
                raise ValueError(f"missing generator: {code}")
            for source in spec["sources"]:
                path = ROOT / source["path"]
                if not path.is_file():
                    raise ValueError(f"missing source: {source['path']}")
                if path.suffix.lower() == ".json":
                    content = json.loads(path.read_bytes())
                    for key in source["columns"]:
                        value = content
                        for part in key.split("."):
                            value = value[part]
                if path.suffix.lower() == ".csv":
                    missing = set(source["columns"]) - _header(path)
                    if missing:
                        raise ValueError(f"missing columns in {source['path']}: {sorted(missing)}")


def build() -> dict:
    registered = {
        item["path"] for item in json.loads((ROOT / "experiment/figures/dhodh/index.json").read_bytes())["selected_figures"]
    }
    registered |= {
        item["path"] for item in json.loads((ROOT / "experiment/validation_figures/index.json").read_bytes())["figures"]
    }
    if registered - FIGURE_SPECS.keys():
        raise ValueError("Unmapped indexed figure")
    registered.update(FIGURE_SPECS)
    for path in registered:
        if not (ROOT / path).is_file():
            raise ValueError(f"Missing registered figure: {path}")
    figures = {path: FIGURE_SPECS[path] for path in sorted(registered)}
    result = {"schema_version": 1, "figures": figures, "tables": TABLE_SPECS}
    _validate_sources(result)
    return result


def main() -> None:
    data = build()
    target = ROOT / OUTPUT
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"course source map: {len(data['figures'])} figures, {len(data['tables'])} tables")


if __name__ == "__main__":
    main()
