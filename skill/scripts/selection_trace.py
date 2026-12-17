#!/usr/bin/env python3
"""Recalculate the DHODH final-candidate selection trace from saved evidence."""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiment"
OUT = EXP / "selection_trace"
CANDIDATE = "CHEMBL4931814"
SMILES = "C[C@H](Oc1ccccc1F)c1nnc2n1CCCC2"


def load_json(relative: str):
    return json.loads((EXP / relative).read_text(encoding="utf-8"))


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_rows(relative: str):
    path = EXP / relative
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def one(rows, key: str, value: str):
    found = [row for row in rows if row.get(key) == value]
    if len(found) != 1:
        raise ValueError(f"Expected one {key}={value}, found {len(found)}")
    return found[0]


def count_and_find(relative: str, key: str, value: str):
    count = 0
    found = []
    for row in read_rows(relative):
        count += 1
        if row.get(key) == value:
            found.append(row)
    if len(found) != 1:
        raise ValueError(f"Expected one {key}={value} in {relative}, found {len(found)}")
    return count, found[0]


def add_stage(stages, order, stage, unit, inputs, retained, failed, excluded,
              candidate_status, evidence, note):
    if inputs != retained + failed + excluded:
        raise ValueError(f"Non-conserving stage {stage}: {inputs} != {retained}+{failed}+{excluded}")
    stages.append({
        "order": order, "stage": stage, "unit": unit, "input": inputs,
        "retained": retained, "failed": failed, "excluded": excluded,
        "candidate_status": candidate_status, "evidence": evidence, "note": note,
    })


def calculate():
    sources = [
        "target_comparison.csv", "admet/validation_report.json",
        "generated/diversity_summary.json", "expanded_screen/filters/filter_flags.csv.gz",
        "expanded_screen/filters/summary.json", "expanded_screen/filters/structure_excluded.csv",
        "expanded_screen/inputs/scored_predictions.csv.gz",
        "expanded_screen/outputs/selected_for_structure_preparation.csv",
        "expanded_screen/inputs/verified_parents.csv",
        "expanded_screen/inputs/parents_without_verified_state.csv",
        "expanded_screen/inputs/verified_states.csv",
        "expanded_screen/inputs/state_scores.csv", "expanded_screen/inputs/phase1_integrity.json",
        "expanded_screen/outputs/parent_scores_valid.csv", "expanded_screen/outputs/pareto_scenarios.csv",
        "expanded_screen/outputs/replay_summary.json", "generated/seeded/summary.json",
        "analogue_evaluation/analogue_results.csv", "analogue_evaluation/summary.json",
        "analogue_evaluation/scaffold_summary.csv",
        "analogue_evaluation/exploratory_subset.csv",
    ]
    for relative in sources:
        if not (EXP / relative).is_file():
            raise FileNotFoundError(relative)

    targets = list(read_rows("target_comparison.csv"))
    dhodh = one(targets, "target", "DHODH")
    if len(targets) != 5 or dhodh["pdb"] != "6J3B" or int(dhodh["curated_unique_structures"]) != 1649:
        raise ValueError("Target comparison changed")

    admet = load_json("admet/validation_report.json")
    generated = load_json("generated/diversity_summary.json")
    filters = load_json("expanded_screen/filters/summary.json")
    replay = load_json("expanded_screen/outputs/replay_summary.json")
    seeded = load_json("generated/seeded/summary.json")
    analogue = load_json("analogue_evaluation/summary.json")

    flag_n, flag = count_and_find("expanded_screen/filters/filter_flags.csv.gz", "id", CANDIDATE)
    scored_n, scored = count_and_find("expanded_screen/inputs/scored_predictions.csv.gz", "id", CANDIDATE)
    selected_n, selected = count_and_find(
        "expanded_screen/outputs/selected_for_structure_preparation.csv", "id", CANDIDATE)
    parent_n, parent = count_and_find("expanded_screen/inputs/verified_parents.csv", "id", CANDIDATE)
    state_n, state = count_and_find("expanded_screen/inputs/verified_states.csv", "id", CANDIDATE)
    score_n, state_score = count_and_find(
        "expanded_screen/inputs/state_scores.csv", "parent_id", CANDIDATE)
    ranked_n, ranked = count_and_find("expanded_screen/outputs/parent_scores_valid.csv", "id", CANDIDATE)
    pareto_n, pareto = count_and_find("expanded_screen/outputs/pareto_scenarios.csv", "id", CANDIDATE)
    analogue_rows = list(read_rows("analogue_evaluation/analogue_results.csv"))
    analogue_n = len(analogue_rows)

    # Recalculate the two ID handoffs where a count alone could hide substitution.
    scored_rows = list(read_rows("expanded_screen/inputs/scored_predictions.csv.gz"))
    selected_rows = list(read_rows("expanded_screen/outputs/selected_for_structure_preparation.csv"))
    parent_rows = list(read_rows("expanded_screen/inputs/verified_parents.csv"))
    structure_excluded_rows = list(read_rows("expanded_screen/filters/structure_excluded.csv"))
    preparation_excluded_rows = list(read_rows("expanded_screen/inputs/parents_without_verified_state.csv"))
    state_rows = list(read_rows("expanded_screen/inputs/verified_states.csv"))
    state_score_rows = list(read_rows("expanded_screen/inputs/state_scores.csv"))
    ranked_rows = list(read_rows("expanded_screen/outputs/parent_scores_valid.csv"))
    pareto_rows = list(read_rows("expanded_screen/outputs/pareto_scenarios.csv"))
    def ids(rows, key="id"):
        values = [row[key] for row in rows]
        if len(values) != len(set(values)):
            raise ValueError(f"Duplicate IDs in {key} handoff")
        return set(values)
    scored_ids = ids(scored_rows)
    selected_ids = ids(selected_rows)
    parent_ids = ids(parent_rows)
    if len(structure_excluded_rows) != 10_204 or not ids(structure_excluded_rows).isdisjoint(scored_ids):
        raise ValueError("Structure-standardization exclusion ledger changed")
    if selected_ids - parent_ids != ids(preparation_excluded_rows):
        raise ValueError("3D-preparation exclusion IDs do not explain the handoff")
    if ids(state_rows, "state_id") != ids(state_score_rows, "state_id"):
        raise ValueError("Prepared and GNINA state IDs differ")
    if {row["id"] for row in state_rows} != parent_ids:
        raise ValueError("Prepared states do not cover every verified parent")
    if ids(ranked_rows) != ids(pareto_rows):
        raise ValueError("Pareto input IDs differ from GNINA parent aggregation")
    eligible_ids = set()
    decision_counts = Counter()
    for row in scored_rows:
        minimum = min(float(row["gnn_pIC50_mean"]), float(row["ecfp_extratrees_pIC50"]))
        gap = abs(float(row["gnn_pIC50_mean"]) - float(row["ecfp_extratrees_pIC50"]))
        decision = "either_model_below_6" if minimum < 6 else (
            "model_gap_above_1.5" if gap > 1.5 else "eligible")
        decision_counts[f'{row["source"]}:{decision}'] += 1
        if decision == "eligible":
            eligible_ids.add(row["id"])
    if dict(decision_counts) != replay["activity_decisions"] or eligible_ids != selected_ids:
        raise ValueError("Activity gate counts or IDs changed")

    # Recalculate post-selection molecular decisions from numeric columns rather
    # than trusting the saved Boolean flags.
    def truth(text):
        if text not in {"True", "False"}:
            raise ValueError(f"Invalid Boolean {text}")
        return text == "True"
    analogue_ids = ids(analogue_rows)
    joint_ids, standard_ids = set(), set()
    for row in analogue_rows:
        activity = (float(row["gnn_pIC50_mean"]) >= 6 and
                    float(row["ecfp_extratrees_pIC50"]) >= 6 and
                    abs(float(row["gnn_pIC50_mean"]) -
                        float(row["ecfp_extratrees_pIC50"])) <= 1.5)
        admet_pass = (
            150 <= float(row["molecular_weight"]) <= 550 and
            -1 <= float(row["logP"]) <= 5 and
            float(row["hydrogen_bond_acceptors"]) <= 10 and
            float(row["hydrogen_bond_donors"]) <= 5 and
            float(row["tpsa"]) <= 140 and
            float(row["Solubility_AqSolDB"]) >= -5 and
            float(row["AMES"]) < .5 and float(row["hERG"]) < .5 and
            float(row["DILI"]) < .7)
        joint = activity and admet_pass
        standard = joint and row["dock_status"] == "standard"
        if (activity != truth(row["activity_pass"]) or
                admet_pass != truth(row["admet_pass"]) or
                joint != truth(row["joint_pass"]) or
                standard != truth(row["standard_eligible"])):
            raise ValueError(f"Analogue threshold flags differ for {row['id']}")
        if joint:
            joint_ids.add(row["id"])
        if standard:
            standard_ids.add(row["id"])
    objectives = [
        ("gnn_pIC50_mean", 1), ("best_CNNaffinity", 1),
        ("Solubility_AqSolDB", 1), ("AMES", -1), ("hERG", -1), ("DILI", -1),
    ]
    standard_rows = [row for row in analogue_rows if row["id"] in standard_ids]
    pareto_ids = set()
    for row in standard_rows:
        point = [float(row[key]) * sign for key, sign in objectives]
        dominated = False
        for other in standard_rows:
            values = [float(other[key]) * sign for key, sign in objectives]
            if all(x >= y for x, y in zip(values, point)) and any(
                    x > y for x, y in zip(values, point)):
                dominated = True
                break
        if not dominated:
            pareto_ids.add(row["id"])
    recorded_pareto = {row["id"] for row in analogue_rows if truth(row["pareto_6"])}
    if pareto_ids != recorded_pareto:
        raise ValueError("Analogue six-objective Pareto IDs changed")
    hit_ids = {row["id"] for row in analogue_rows
               if row["id"] in pareto_ids and float(row["nearest_train_tanimoto"]) >= .4}
    recorded_hits = {row["id"] for row in analogue_rows if truth(row["exploratory_hit"])}
    subset_ids = ids(list(read_rows("analogue_evaluation/exploratory_subset.csv")))
    if hit_ids != recorded_hits or hit_ids != subset_ids:
        raise ValueError("Analogue similarity-filtered IDs changed")
    scaffold_rows = list(read_rows("analogue_evaluation/scaffold_summary.csv"))
    scaffold_ids = ids(scaffold_rows, "scaffold_id")
    scaffold_members = set()
    for row in scaffold_rows:
        members = set(row["members"].split("|"))
        if len(members) != int(row["n"]):
            raise ValueError(f"Scaffold member count changed: {row['scaffold_id']}")
        expected = {x["id"] for x in analogue_rows if x["scaffold_id"] == row["scaffold_id"]}
        if members != expected:
            raise ValueError(f"Scaffold member IDs changed: {row['scaffold_id']}")
        scaffold_members.update(members)
    if scaffold_members != analogue_ids or len(scaffold_ids) != 104:
        raise ValueError("Analogue scaffold coverage changed")
    pareto_scaffolds = {row["scaffold_id"] for row in analogue_rows if row["id"] in pareto_ids}
    hit_scaffolds = {row["scaffold_id"] for row in analogue_rows if row["id"] in hit_ids}
    if len(pareto_scaffolds) != 29 or len(hit_scaffolds) != 3:
        raise ValueError("Pareto or final-hit scaffold count changed")

    identity_rows = [scored, selected, parent, state, ranked, pareto]
    for row in identity_rows:
        smiles = row.get("canonical_smiles") or row.get("state_smiles")
        if smiles != SMILES:
            raise ValueError("Candidate identity changed across handoffs")
    if state["state_id"] != state_score["state_id"] or ranked["best_state_id"] != state["state_id"]:
        raise ValueError("Candidate state linkage changed")
    if flag["source"] != "ChEMBL" or int(flag["filter_mask"]) != 0:
        raise ValueError("Candidate did not pass the recorded property filter")
    if selected["activity_decision"] != "eligible" or selected["near_training"] != "True":
        raise ValueError("Candidate activity/domain handoff changed")
    if pareto["front_activity_docking_admet"] != "True" or pareto["domain_and_agreement"] != "True":
        raise ValueError("Candidate final-front membership changed")
    if replay["final_priority_ids"] != [CANDIDATE]:
        raise ValueError("Final priority changed")

    chembl = filters["first_outcome_counts"]["ChEMBL"]
    reinvent = filters["first_outcome_counts"]["REINVENT"]
    linkage = filters["downstream_linkage"]
    filter_pass = chembl["pass"] + reinvent["pass"]
    filter_failed = chembl["failed_input"]
    filter_excluded = flag_n - filter_pass - filter_failed
    activity_below = sum(v for k, v in replay["activity_decisions"].items()
                         if k.endswith("either_model_below_6"))
    activity_gap = sum(v for k, v in replay["activity_decisions"].items()
                       if k.endswith("model_gap_above_1.5"))
    structure_excluded = selected_n - parent_n

    stages = []
    add_stage(stages, 1, "target_comparison", "target", len(targets), 1, 0, len(targets)-1,
              "DHODH selected", "experiment/target_comparison.csv",
              "Five targets were compared under one curation rule; this is not a global target search.")
    add_stage(stages, 2, "ChEMBL_ADMET_inference", "input row", admet["expected_rows"], admet["ok"],
              admet["failed"], 0, "successful row; later filter mask 0",
              "experiment/admet/validation_report.json",
              "Neural inference is bound by stored output and weight hashes; this audit does not rerun it.")
    add_stage(stages, 3, "initial_REINVENT_validity", "generated row", generated["returned_rows"],
              generated["rdkit_valid_rows"], generated["returned_rows"]-generated["rdkit_valid_rows"], 0,
              "not applicable; generated library precedes candidate selection",
              "experiment/generated/diversity_summary.json", "Validity means RDKit parse and sanitize success.")
    add_stage(stages, 4, "property_ADMET_filter", "ChEMBL or valid REINVENT row", flag_n,
              filter_pass, filter_failed, filter_excluded, "passed; filter_mask=0",
              "experiment/expanded_screen/filters/filter_flags.csv.gz",
              "First-outcome accounting uses failed input, physicochemical, solubility, toxicity, then pass.")
    standardized = sum(x["saved_activity_predictions"] for x in linkage.values())
    standardization_excluded = sum(x["structure_excluded_before_activity_inference"] for x in linkage.values())
    add_stage(stages, 5, "structure_standardization_and_deduplication", "filter-pass structure",
              filter_pass, standardized, 0, standardization_excluded, "retained with row_id 1027637",
              "experiment/expanded_screen/filters/structure_excluded.csv",
              "Exclusions include fragments, unsupported elements, duplicates, and known DHODH structures.")
    add_stage(stages, 6, "two_model_activity_gate", "scored structure", scored_n, selected_n, 0,
              activity_below + activity_gap, "eligible; rank 2",
              "experiment/expanded_screen/outputs/selected_for_structure_preparation.csv",
              "Both pIC50 predictions are at least 6 and their absolute difference is at most 1.5.")
    add_stage(stages, 7, "3D_structure_preparation", "parent molecule", selected_n, parent_n, 0,
              structure_excluded, "retained as one neutral state",
              "experiment/expanded_screen/inputs/parents_without_verified_state.csv",
              "The exclusion ledger accounts for every selected parent without a verified state.")
    invalid_states = replay["ranking"]["invalid_states"]
    add_stage(stages, 8, "GNINA_state_validation", "prepared molecular state", state_n,
              replay["ranking"]["valid_states"], invalid_states, 0, "one valid state; nine poses",
              "experiment/expanded_screen/inputs/phase1_integrity.json",
              "Six states, corresponding to 54 poses, failed sanitization.")
    add_stage(stages, 9, "GNINA_parent_aggregation", "prepared parent", parent_n, ranked_n, 0,
              parent_n-ranked_n, "retained; best state CHEMBL4931814_s1",
              "experiment/expanded_screen/outputs/parent_scores_valid.csv",
              "Two parents lost every state after state validation.")
    full_front = replay["front_counts"]["activity_docking_admet"]
    add_stage(stages, 10, "six_objective_Pareto", "GNINA-retained parent", ranked_n, full_front, 0,
              ranked_n-full_front, "on the six-objective Pareto front",
              "experiment/expanded_screen/outputs/pareto_scenarios.csv",
              "Activity, CNNaffinity, and logS are maximized; AMES, hERG, and DILI are minimized.")
    final_n = replay["front_counts"]["full_objective_front_with_domain_and_agreement"]
    add_stage(stages, 11, "exploratory_domain_and_agreement", "six-objective Pareto parent",
              full_front, final_n, 0, full_front-final_n, "sole retained priority",
              "experiment/expanded_screen/outputs/replay_summary.json",
              "Tanimoto >=0.40 and model disagreement <=1.5 are project heuristics, not validated boundaries.")
    add_stage(stages, 12, "candidate_conditioned_Mol2Mol", "requested generated row", seeded["requested"],
              seeded["unique_nonparent"], seeded["invalid"],
              seeded["exact_parent_rows"] + seeded["duplicate_nonparent_rows"],
              "used as the single Mol2Mol parent", "experiment/generated/seeded/summary.json",
              "The 262 retained rows are unique non-parent generated structures across 104 Murcko scaffolds.")
    if seeded["returned"] != seeded["valid"] + seeded["invalid"]:
        raise ValueError("Mol2Mol validity count changed")
    if seeded["valid"] != seeded["exact_parent_rows"] + seeded["duplicate_nonparent_rows"] + seeded["unique_nonparent"]:
        raise ValueError("Mol2Mol deduplication count changed")
    joint = analogue["counts"]["joint_pass"]["molecules"]
    add_stage(stages, 13, "analogue_activity_ADMET_joint_gate", "unique generated analogue", analogue_n,
              joint, 0, analogue_n-joint, "reference only; parent is not one of the 262 analogues",
              "experiment/analogue_evaluation/analogue_results.csv",
              "All 262 analogues received activity and ADMET predictions; exclusion means rule failure.")
    pareto_analogues = analogue["counts"]["pareto_6"]["molecules"]
    add_stage(stages, 14, "analogue_six_objective_Pareto", "joint-pass analogue", joint,
              pareto_analogues, 0, joint-pareto_analogues,
              "reference parent retained outside analogue ranking",
              "experiment/analogue_evaluation/summary.json",
              "The 65 non-dominated analogues span 29 Murcko scaffolds.")
    final_analogues = analogue["counts"]["exploratory_hit"]["molecules"]
    add_stage(stages, 15, "analogue_similarity_filter", "six-objective Pareto analogue",
              pareto_analogues, final_analogues, 0, pareto_analogues-final_analogues,
              "reference parent retained outside analogue ranking",
              "experiment/analogue_evaluation/exploratory_subset.csv",
              "The seven exploratory hits pass nearest-training Tanimoto >=0.40 and span three scaffolds.")

    candidate = {
        "id": CANDIDATE, "source": "ChEMBL", "row_id": int(scored["row_id"]),
        "canonical_isomeric_smiles": SMILES, "PDB": "6J3B",
        "state_id": state["state_id"], "state_charge": int(state["charge"]),
        "poses": int(state_score["pose_count"]),
        "AttentiveFP_pIC50": float(scored["gnn_pIC50_mean"]),
        "ExtraTrees_pIC50": float(scored["ecfp_extratrees_pIC50"]),
        "model_gap": float(selected["model_gap"]),
        "nearest_train_Tanimoto": float(scored["nearest_train_tanimoto"]),
        "CNNscore": float(ranked["best_CNNscore"]),
        "CNNaffinity": float(ranked["best_CNNaffinity"]),
        "logS": float(scored["Solubility_AqSolDB"]), "AMES": float(scored["AMES"]),
        "hERG": float(scored["hERG"]), "DILI": float(scored["DILI"]),
        "final_priority": True,
    }
    summary = {
        "schema_version": 1, "candidate": CANDIDATE,
        "stage_count": len(stages), "all_stages_conserve_counts": True,
        "key_counts": {
            "ChEMBL_input_rows": admet["expected_rows"], "initial_REINVENT_valid": generated["rdkit_valid_rows"],
            "combined_filter_rows": flag_n, "combined_filter_pass": filter_pass,
            "activity_scored": scored_n, "activity_gate": selected_n,
            "structure_verified_parents": parent_n, "GNINA_input_states": state_n,
            "GNINA_valid_states": replay["ranking"]["valid_states"],
            "Pareto_input_parents": ranked_n, "six_objective_Pareto": full_front,
            "final_priority": final_n, "Mol2Mol_unique_analogues": analogue_n,
            "analogue_joint_pass": joint, "analogue_exploratory_hits": final_analogues,
            "analogue_six_objective_Pareto": pareto_analogues,
            "Mol2Mol_Murcko_scaffolds": len(scaffold_ids),
            "Pareto_Murcko_scaffolds": len(pareto_scaffolds),
            "exploratory_hit_Murcko_scaffolds": len(hit_scaffolds),
        },
        "denominator_rules": [
            "Rows, molecular states, parent molecules, and Murcko scaffolds are separate units.",
            "2,509 is the structure-verified parent input; 2,507 is the parent population after invalid-state removal.",
            "The 262 post-selection analogues exclude the reference parent; activity.csv contains 262 analogues plus one parent control.",
            "Failures are computational failures. Rule-based removals are recorded as exclusions.",
        ],
        "reproducibility_boundary": [
            "This audit recalculates counts and ID linkage from saved predictions and ledgers.",
            "It does not rerun ADMET, activity models, 3D generation, GNINA, or REINVENT4.",
            "The initial ChEMBL input and model outputs are bound by hashes in their original provenance files.",
        ],
        "id_linkage_checks": {
            "activity_eligible_IDs_equal_selected_IDs": True,
            "3D_exclusion_ledger_equals_selected_minus_verified": True,
            "prepared_state_IDs_equal_GNINA_state_IDs": True,
            "Pareto_parent_IDs_equal_GNINA_retained_parent_IDs": True,
            "analogue_flags_equal_recalculated_numeric_rules": True,
            "analogue_Pareto_IDs_equal_recalculated_IDs": True,
            "exploratory_subset_IDs_equal_similarity_filtered_Pareto_IDs": True,
            "scaffold_members_cover_all_analogue_IDs_once": True,
        },
        "exclusion_ledgers": {
            "structure_standardization": dict(sorted(Counter(
                row["reason"] for row in structure_excluded_rows).items())),
            "3D_preparation": {
                "excluded_parent_count": len(preparation_excluded_rows),
                "reason_field_complete": all(bool(row["reasons"].strip()) for row in preparation_excluded_rows),
            },
            "activity_gate": dict(sorted(decision_counts.items())),
        },
        "sources": {relative: digest(EXP / relative) for relative in sources},
    }
    return stages, candidate, summary


def encoded_json(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def encoded_csv(rows) -> bytes:
    import io
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().replace("\r\n", "\n").encode("utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="recalculate and compare existing trace outputs")
    args = parser.parse_args(argv)
    stages, candidate, summary = calculate()
    outputs = {
        "trace.csv": encoded_csv(stages),
        "candidate.json": encoded_json(candidate),
        "summary.json": encoded_json(summary),
    }
    if args.verify:
        for name, expected in outputs.items():
            path = OUT / name
            if not path.is_file() or path.read_bytes() != expected:
                raise SystemExit(f"BLOCKED: selection trace differs: {name}")
        print(json.dumps({"status": "pass", "candidate": CANDIDATE,
                          "stages": len(stages), "final_priority": 1,
                          "analogue_hits": summary["key_counts"]["analogue_exploratory_hits"]}))
        return
    OUT.mkdir(parents=True, exist_ok=True)
    for name, content in outputs.items():
        (OUT / name).write_bytes(content)
    print(json.dumps({"status": "written", "output": str(OUT), "stages": len(stages)}))


if __name__ == "__main__":
    main()
