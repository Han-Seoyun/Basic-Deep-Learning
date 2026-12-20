#!/usr/bin/env python3
"""Build the compact, course-facing evidence trace from saved experiment outputs."""

from __future__ import annotations

import csv
from collections import Counter
import json
from pathlib import Path


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _rows(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def build(root: Path) -> dict:
    exp = root / "experiment"
    trace = _rows(exp / "selection_trace" / "trace.csv")
    candidate = _json(exp / "selection_trace" / "candidate.json")
    target = _json(exp / "target.json")
    source_review = _json(exp / "source_review" / "summary.json")
    filters = _json(exp / "expanded_screen" / "filters" / "summary.json")
    integrity = _json(exp / "expanded_screen" / "inputs" / "phase1_integrity.json")
    generated = _json(exp / "generated" / "seeded" / "summary.json")
    analogues = _json(exp / "analogue_evaluation" / "summary.json")

    failure_messages = Counter(row["message"] for row in _rows(exp / "admet/failures.csv"))
    exclusions = _rows(exp / "expanded_screen/inputs/parents_without_verified_state.csv")
    reasons = Counter(next((code for code in ("no_MMFF", "embed_failed")
                            if row["reasons"].endswith(code)), row["reasons"]) for row in exclusions)
    if len(exclusions) != int(trace[6]["excluded"]) or sum(failure_messages.values()) != int(trace[1]["failed"]):
        raise ValueError("Failure ledger differs from the screening counts")
    target_public = next(item for item in source_review["targets"] if item["gene"] == "DHODH")
    candidate_steps = [
        [
            int(row["order"]), row["stage"], int(row["input"]),
            int(row["retained"]), int(row["failed"]), int(row["excluded"]),
        ]
        for row in trace
        if int(row["order"]) <= 12
    ]

    output = {
        "candidate_trace": {
            "id": candidate["id"],
            "species": "Homo sapiens",
            "target": "DHODH",
            "pdb": candidate["PDB"],
            "state_id": candidate["state_id"],
            "row_id": candidate["row_id"], "predictions": {
                key: candidate[key]
                for key in (
                    "AttentiveFP_pIC50",
                    "ExtraTrees_pIC50",
                    "model_gap",
                    "nearest_train_Tanimoto",
                    "CNNscore",
                    "CNNaffinity",
                    "logS",
                    "AMES",
                    "hERG",
                    "DILI",
                )
            },
            "stage_columns": "order,stage,input,retained,failed,excluded",
            "candidate_status": [r["candidate_status"] for r in trace[:12]],
            "stages": candidate_steps,
            "bindings": [
                {"path": "experiment/selection_trace/trace.csv", "columns": "stage,unit,input,retained,failed,excluded,candidate_status,evidence"},
                {"path": "experiment/selection_trace/candidate.json", "fields": "id,PDB,state_id and named measurements"},
            ],
        },
        "failures_and_exclusions": {
            "rule": "입력 실패 15행은 확대 입력에도 포함된 동일 행이다. 생성 무효, 계산 실패, 규칙 제외를 구분한다.",
            "input_failure_messages": dict(failure_messages),
            "preparation_exclusion_reasons": dict(reasons),
            "filter_failures": {
                "ChEMBL_failed_input": filters["first_outcome_counts"]["ChEMBL"]["failed_input"],
                "initial_REINVENT_invalid": next(row[4] for row in candidate_steps if row[0] == 3),
            },
            "structure_exclusions": filters["structure_exclusions"],
            "gnina_sanitization": {
                "failed_states": integrity["sanitize_failure_state_count"],
                "failed_poses": integrity["sanitize_failure_pose_count"],
                "state_ids": sorted(integrity["sanitize_failure_states"]),
                "handling": "실패 state·pose 제외, 유효 state만 parent 집계",
            },
            "bindings": [
                {"path": "experiment/admet/failures.csv", "columns": "row_id,chembl_id,stage,message"},
                {"path": "experiment/expanded_screen/filters/summary.json", "fields": "first_outcome_counts,structure_exclusions,criteria"},
                {"path": "experiment/expanded_screen/inputs/phase1_integrity.json", "fields": "sanitize_failure_state_count,sanitize_failure_pose_count,sanitize_failure_states"},
                {"path": "experiment/expanded_screen/inputs/parents_without_verified_state.csv", "columns": "id,source,rank,reasons"},
            ],
        },
        "target_and_structure": {
            "disease": target["disease"],
            "target": target["target"],
            "action": target["action"],
            "role_hypothesis": target["hypothesis"],
            "uniprot": target["uniprot"],
            "chembl_id": target["chembl_id"],
            "pdb": target_public["pdb"],
            "species": target["pdb"]["species"],
            "resolution_A": target_public["resolution_A"],
            "structure_doi": target_public["structure_doi"],
            "reference_ligand": target["pdb"]["ligand"],
            "chain": target["pdb"]["chain"], "mutation": target["pdb"]["mutation"],
            "sources": target["sources"][:3],
            "curation": {"path": "experiment/source_review/summary.json", "fields": "targets.gene,pdb,resolution_A,structure_doi"},
            "binding": {"path": "experiment/target.json", "fields": "disease,target,action,hypothesis,selection_basis,pdb,sources"},
        },
        "mol2mol_evaluation": {
            "method": generated["method"],
            "parent": generated["parent"],
            "seed": generated["seed"],
            "requested": generated["requested"],
            "valid": generated["valid"],
            "invalid": generated["invalid"],
            "exact_parent_rows": generated["exact_parent_rows"],
            "duplicate_nonparent_rows": generated["duplicate_nonparent_rows"],
            "unique_nonparent": generated["unique_nonparent"],
            "murcko_scaffolds": generated["distinct_nonempty_scaffolds"],
            "evaluation_counts": {
                key: analogues["counts"][key]
                for key in ("activity_pass", "admet_pass", "joint_pass", "dock_available", "pareto_6", "exploratory_hit")
            },
            "dock_exceptions": analogues["exceptions"],
            "criteria": {
                "activity": "두 pIC50 ≥ 6, model gap ≤ 1.5",
                "ADMET": "저장된 물성·logS·AMES·hERG·DILI 기준",
                "docking": "GNINA valid state/pose, CNNscore and CNNaffinity retained",
                "ranking": "joint-pass에서 6-objective Pareto, 그 뒤 nearest-training Tanimoto >= 0.40",
            },
            "bindings": [
                {"path": "experiment/generated/seeded/summary.json", "fields": "parent,seed,requested,valid,invalid,exact_parent_rows,duplicate_nonparent_rows,unique_nonparent,distinct_nonempty_scaffolds"},
                {"path": "experiment/analogue_evaluation/analogue_results.csv", "columns": "id,activity_pass,admet_pass,dock_status,pareto_6,exploratory_hit,scaffold_id"},
                {"path": "experiment/analogue_evaluation/summary.json", "fields": "counts,exceptions,pareto,similarity_sensitivity"},
            ],
        },
    }
    return output


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    output_path = root / "experiment" / "selection_trace" / "course_trace.json"
    output_path.write_text(
        json.dumps(build(root), ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n"
    )
    print(output_path.relative_to(root).as_posix())


if __name__ == "__main__":
    main()
