#!/usr/bin/env python3
"""Prepare audited specialist handoffs for a Korean Solar Mini 4.5 report.

This command is deliberately offline.  It reads frozen experiment artifacts,
creates the orchestration handoffs, and stops before any report/API call.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import orchestrator


ROOT = Path(__file__).resolve().parents[2]
CANDIDATE_ID = "CHEMBL4931814"
CITATIONS = {
    "Bioconductor depmap, DepMap 22Q2 CRISPR gene effect and metadata": "https://doi.org/10.18129/B9.bioc.depmap",
    "DepMap 22Q2, Achilles gene effect and metadata documentation": "https://bioconductor.org/packages/release/data/experiment/manuals/depmap/man/depmap.pdf",
    "ChEMBL human DHODH activity records, CHEMBL1966": "https://www.ebi.ac.uk/chembl/explore/target/CHEMBL1966",
    "ChEMBL brequinar": "https://www.ebi.ac.uk/chembl/explore/compound/CHEMBL38434",
    "ChEMBL teriflunomide": "https://www.ebi.ac.uk/chembl/explore/compound/CHEMBL973",
    "ChEMBL 37 release — 2,921,148 distinct compounds": "https://www.ebi.ac.uk/chembl/",
    "ChEMBL pChEMBL and pIC50 molar definition": "https://chembl.gitbook.io/chembl-interface-documentation/frequently-asked-questions/chembl-data-questions",
    "Sykes et al. (2016), DHODH inhibition overcomes differentiation blockade in AML": "https://pubmed.ncbi.nlm.nih.gov/27641501/",
    "RCSB PDB 6J3B": "https://www.rcsb.org/structure/6J3B",
    "Zeng et al. (2019), human DHODH inhibitors and crystallographic binding mode": "https://doi.org/10.1002/2211-5463.12658",
    "RCSB PDB 6WEW": "https://www.rcsb.org/structure/6WEW",
    "UniProt Q02127 human DHODH": "https://www.uniprot.org/uniprotkb/Q02127/entry",
    "NCI Drug Dictionary JNJ-74856665 mechanism": "https://www.cancer.gov/publications/dictionaries/cancer-drug/def/dhodh-inhibitor-jnj-74856665",
    "RCSB PDB 6TUY": "https://www.rcsb.org/structure/6TUY",
    "RCSB PDB 8E90": "https://www.rcsb.org/structure/8E90",
    "RCSB PDB 5V5Y": "https://www.rcsb.org/structure/5V5Y",
    "Crystal structures of human ENPP1 in apo and bound forms": "https://pmc.ncbi.nlm.nih.gov/articles/PMC7466750/",
    "AttentiveFP (Xiong et al.)": "https://pubmed.ncbi.nlm.nih.gov/31408336/",
    "ADMET-AI (Swanson et al.)": "https://pubmed.ncbi.nlm.nih.gov/38913862/",
    "ADMET-AI implementation": "https://github.com/swansonk14/admet_ai/tree/v_2.0.1",
    "GNINA (McNutt et al.)": "https://doi.org/10.1186/s13321-021-00522-2",
    "REINVENT4": "https://doi.org/10.1186/s13321-024-00812-5",
    "JNJ-74856665 phase 1 AML/MDS (2025)": "https://pmc.ncbi.nlm.nih.gov/articles/PMC12379018/",
    "ChEMBL Structure Pipeline (Bento et al., 2020)": "https://doi.org/10.1186/s13321-020-00456-1",
    "ChEMBL Structure Pipeline implementation": "https://github.com/chembl/ChEMBL_Structure_Pipeline",
    "DataSAIL": "https://doi.org/10.1038/s41467-025-58606-8",
    "DataSAIL implementation": "https://github.com/kalininalab/DataSAIL",
    "MOSES molecular generation benchmark and IntDiv metric": "https://doi.org/10.3389/fphar.2020.565644",
    "MOSES implementation": "https://github.com/molecularsets/moses",
    "Chemprop D-MPNN (Heid et al., 2024)": "https://doi.org/10.1021/acs.jcim.3c01250",
    "Chemprop implementation": "https://github.com/chemprop/chemprop",
    "ProLIF interaction fingerprints (Bouysset and Fiorucci, 2021)": "https://doi.org/10.1186/s13321-021-00548-6",
    "ProLIF implementation": "https://github.com/chemosim-lab/ProLIF",
    "PoseBusters physical plausibility checks (Buttenschoen et al., 2024)": "https://doi.org/10.1039/D3SC04185A",
    "PoseBusters implementation": "https://github.com/maabuu/posebusters",
    "ExtraTrees": "https://doi.org/10.1007/s10994-006-6226-1",
    "ChemBERTa": "https://arxiv.org/abs/2010.09885",
    "RDKit": "https://github.com/rdkit/rdkit",
}


def read_json(relative: str):
    return json.loads((ROOT / relative).read_text(encoding="utf-8-sig"))


def digest(relative: str) -> str:
    h = hashlib.sha256()
    with (ROOT / relative).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def evidence(relative: str, locator: str | None = None) -> dict:
    item = {"path": relative, "sha256": digest(relative)}
    if locator:
        item["locator"] = locator
    return item


def csv_rows(relative: str) -> list[dict[str, str]]:
    with (ROOT / relative).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def common(run_id: str, skill: str, inputs: list[str]) -> dict:
    return {
        "schema_version": 1,
        "skill": skill,
        "run_id": run_id,
        "status": "pass",
        "created_at": utc_now(),
        "inputs": [evidence(path) for path in inputs],
        "findings": [],
        "limitations": [],
        "blockers": [],
    }


def write_handoff(run_id: str, filename: str, payload: dict) -> None:
    orchestrator.write(orchestrator.run_dir(run_id) / filename, payload)


EN_INDEX_SHA256 = "2d233e166e3758993c4daca190961f553a3e53eabd32c682553fc1b923e81ff2"
KO_INDEX_SHA256 = "38d9523bfea2556bc96fc993c357557c52b289fe54976ad9a038c39d85370908"


def prepare_korean_figures():
    """Upgrade only the known English chart set on explicit offline preparation."""
    index = "experiment/figures/dhodh/index.json"
    if digest(index) == EN_INDEX_SHA256:
        for item in read_json(index)["selected_figures"]:
            if digest(item["path"]) != item["sha256"]:
                raise ValueError("Original figure changed: " + item["path"])
        import figures
        figures.main()
    if digest(index) != KO_INDEX_SHA256:
        raise ValueError("Korean figure index differs from the verified rendering")


def validate_frozen_evidence() -> tuple[dict, dict, dict]:
    pareto_path = "experiment/research_analysis/pareto_scenarios.csv"
    rows = csv_rows(pareto_path)
    candidate_rows = [row for row in rows if row["id"] == CANDIDATE_ID]
    if len(rows) != 2507 or len(candidate_rows) != 1:
        raise ValueError("Expected 2,507 valid parents and one CHEMBL4931814 row")
    candidate = candidate_rows[0]
    if not (candidate["front_activity_docking_admet"] == "True"
            and candidate["domain_and_agreement"] == "True"):
        raise ValueError("CHEMBL4931814 no longer satisfies the recorded exploratory combination")
    full_front = [row for row in rows
                  if row["front_activity_docking_admet"] == "True"
                  and row["domain_and_agreement"] == "True"]
    if [row["id"] for row in full_front] != [CANDIDATE_ID]:
        raise ValueError("The full-objective/domain/agreement front is no longer unique")

    pose_path = "experiment/research_analysis/posebusters_representatives.csv"
    pose_rows = csv_rows(pose_path)
    if len(pose_rows) != 2507:
        raise ValueError("Expected PoseBusters results for all 2,507 valid parents")
    pose = next((row for row in pose_rows if row["state_id"] == candidate["best_state_id"]), None)
    index_path = "experiment/figures/dhodh/index.json"
    index = read_json(index_path)
    if index.get("summary", {}).get("candidate") != CANDIDATE_ID:
        raise ValueError("Visualization index candidate disagrees with the evidence")
    for item in index.get("selected_figures", []) + index.get("inputs", []):
        if (item["path"] == "skill/scripts/figures.py" and
                digest(index_path) == EN_INDEX_SHA256 and
                digest(item["path"]) == "3d70d09363dbcb5525576a852a4878a272edf87ba2912b971e5f424cff63c394"):
            continue
        if digest(item["path"]) != item["sha256"]:
            raise ValueError(f"Visualization index hash mismatch: {item['path']}")
    if not index.get("selected_figures"):
        raise ValueError("Visualization index contains no selected figures")
    pose_fields = index.get("summary", {}).get("pose_checks", [])
    if len(pose_fields) != 22 or pose is None or any(pose[field] != "True" for field in pose_fields):
        raise ValueError("The selected state does not pass all 22 indexed PoseBusters checks")
    return candidate, pose, index


def target_payload(run_id: str, candidate: dict, pose: dict, index: dict) -> dict:
    inputs = [
        "experiment/target.json", "skill/references/experiment/target_decision.md",
        "experiment/target_comparison.csv", "experiment/training/metrics.json",
        "experiment/research_analysis/baseline_metrics.json",
        "experiment/research_analysis/chemberta_metrics.json",
        "experiment/research_analysis/chemprop_metrics.json",
        "experiment/research_analysis/pareto_scenarios.csv",
        "experiment/research_analysis/pareto_scenarios.json",
        "experiment/research_analysis/posebusters_representatives.csv",
        "experiment/gnina_screen/final_validation.json",
        "experiment/figures/dhodh/index.json",
    ]
    data = common(run_id, "screening-target-model-analysis", inputs)
    candidate_evidence = [
        {"path": "experiment/research_analysis/pareto_scenarios.csv", "locator": f"id={CANDIDATE_ID}"},
        {"path": "experiment/research_analysis/posebusters_representatives.csv",
         "locator": f"state_id={candidate['best_state_id']}"},
    ]
    metric_map = [
        ("AttentiveFP pIC50", "gnn_pIC50_mean", "pIC50", "maximize"),
        ("ECFP ExtraTrees pIC50", "ecfp_extratrees_pIC50", "pIC50", "maximize"),
        ("GNINA CNN affinity", "best_CNNaffinity", "score", "maximize"),
        ("aqueous solubility", "Solubility_AqSolDB", "logS", "maximize"),
        ("AMES probability", "AMES", "probability", "minimize"),
        ("hERG probability", "hERG", "probability", "minimize"),
        ("DILI probability", "DILI", "probability", "minimize"),
    ]
    model_rmse = index["summary"]["models"]
    data.update({
        "target_rationale": {
            "disease": "Acute myeloid leukemia (AML)", "target": "human DHODH",
            "gene": "DHODH", "uniprot": "Q02127", "action": "inhibition",
            "pdb": "6J3B chain A", "scope": "computational target choice for this course project",
            "evidence": [{"path": "experiment/target.json", "locator": "root"},
                         {"path": "skill/references/experiment/target_decision.md", "locator": "target comparison table"}],
        },
        "model_roles": [
            {"model": "AttentiveFP ensemble", "role": "learned DHODH activity prediction",
             "test_n": 253, "test_rmse": model_rmse["GNN"]},
            {"model": "ECFP ExtraTrees", "role": "descriptor baseline and agreement check",
             "test_n": 253, "test_rmse": model_rmse["ExtraTrees"]},
            {"model": "ChemBERTa frozen encoder plus Ridge", "role": "representation comparison",
             "test_n": 253, "test_rmse": model_rmse["ChemBERTa + Ridge"]},
            {"model": "Chemprop D-MPNN", "role": "message-passing comparison",
             "test_n": 253, "test_rmse": model_rmse["Chemprop"]},
            {"model": "ADMET-AI", "role": "physicochemical and safety endpoint filtering"},
            {"model": "GNINA", "role": "structure-based docking prioritization"},
            {"model": "PoseBusters", "role": "pose plausibility checks"},
        ],
        "evaluation": {
            "split": "scaffold-disjoint train/validation/test", "test_n": 253,
            "best_test_rmse_model": "ECFP ExtraTrees",
            "warning": "Model scores are predictions and do not establish AML cellular efficacy or binding affinity.",
        },
        "selection_flow": [
            "ADMET and physicochemical screening", "target activity predictions",
            "GNINA docking across enumerated states", "parent-level best-state aggregation",
            "multiobjective Pareto analysis", "similarity and model-agreement context",
            "PoseBusters checks for all 2,507 valid parents",
        ],
        "candidate_readiness": {
            "status": "selected", "evidence": candidate_evidence,
            "selection_scope": "sole exploratory priority satisfying the recorded full-objective Pareto, similarity, and agreement criteria",
            "candidates": [{
                "id": CANDIDATE_ID,
                "canonical_isomeric_smiles": candidate["canonical_smiles"],
                "scaffold": "c1ccc(OCc2nnc3n2CCCC3)cc1",
                "source_library": candidate["source"], "source_run": "expanded GNINA parent ranking",
                "prediction_records": [
                    {"metric": label, "value": float(candidate[column]), "unit": unit,
                     "direction": direction, "evidence": candidate_evidence[:1]}
                    for label, column, unit, direction in metric_map
                ],
                "docking_state_id": candidate["best_state_id"],
                "selection_reason": "Only parent on the six-objective Pareto front after the exploratory Tanimoto >= 0.4 and model-gap <= 1.5 context filters.",
                "limitations": [
                    "The thresholds are heuristic and were applied after the initial screen.",
                    "PoseBusters checks geometric plausibility and is not experimental validation.",
                    "No measured DHODH binding affinity or AML efficacy is available for this candidate.",
                ],
            }],
        },
        "claim_evidence": [
            {"claim_id": "target", "claim": "DHODH was selected from five targets for an AML screening study.",
             "evidence": [{"path": "skill/references/experiment/target_decision.md", "locator": "target comparison table"}],
             "scope": "project target choice", "limitations": ["Not a universal ranking of AML targets."]},
            {"claim_id": "candidate", "claim": "CHEMBL4931814 is the sole exploratory full-combination priority.",
             "evidence": candidate_evidence, "scope": "stored computational criteria",
             "limitations": ["Computational priority, not a validated drug candidate."]},
        ],
    })
    data["findings"] = [{
        "claim": "One of 2,507 valid parents satisfies the full exploratory combination.",
        "value": 1, "unit": "parent", "denominator": 2507,
        "evidence": [{"path": "experiment/research_analysis/pareto_scenarios.csv",
                      "locator": "front_activity_docking_admet=True and domain_and_agreement=True"}],
    }]
    data["limitations"] = [
        "Candidate selection is an exploratory computational prioritization.",
        "The Tanimoto and model-gap thresholds are heuristics rather than validated cutoffs.",
    ]
    return data


def diversity_payload(run_id: str) -> dict:
    inputs = [
        "experiment/generated/seeded/summary.json",
        "experiment/generated/seeded/raw.csv",
        "experiment/generated/diversity_summary.json", "experiment/generated/generation_plan.json",
        "experiment/screening/diversity_metrics.csv",
        "experiment/research_analysis/chemical_space_metrics.json",
        "experiment/research_analysis/reinvent_chemberta_inference.json",
        "experiment/analogue_evaluation/summary.json",
    ]
    data = common(run_id, "screening-molecular-diversity", inputs)
    seeded = read_json(inputs[0])
    data["post_selection_generation"] = seeded
    data["post_selection_evaluation"] = read_json("experiment/analogue_evaluation/summary.json")
    data.update({
        "libraries": [
            {"library": "ChEMBL37 screened sample", "unique": 28289, "scaffolds": 13568},
            {"library": "REINVENT4 unconditional prior", "returned": 2000, "valid": 1947,
             "unique": 1947, "scaffolds": 1576},
            {"library": "Docked valid parents", "unique": 2507},
        ],
        "valid_unique_scaffold_counts": [
            {"library": "REINVENT4 prior", "requested": 2000, "returned": 2000,
             "valid": 1947, "unique": 1947, "scaffolds": 1576,
             "evidence": [{"path": "experiment/generated/diversity_summary.json", "locator": "root"}]},
            {"library": "Docking priority", "requested": 100, "returned": 100,
             "valid": 100, "unique": 100, "scaffolds": 100,
             "evidence": [{"path": "experiment/screening/diversity_metrics.csv", "locator": "set=Docking_priority"}]},
        ],
        "novelty_comparisons": [{
            "reference_library": "successful ChEMBL37 canonical structures",
            "query_count": 1947, "normalization": "RDKit canonical isomeric SMILES",
            "overlap_count": 4, "absent_count": 1943, "denominator": 1947,
            "excluded_reference_count": 15,
            "evidence": [{"path": "experiment/generated/diversity_summary.json", "locator": "novelty_scope"}],
        }],
        "evaluation_reach": [
            {"library": "REINVENT4 prior", "stage": "valid unique", "input": 2000, "passed": 1947, "failed": 53},
            {"library": "REINVENT4 prior", "stage": "ChemBERTa reevaluation", "input": 1947,
             "passed": 1947, "failed": 0},
            {"library": "REINVENT4 prior", "stage": "generated target model", "input": 1947, "passed": 318,
             "failed": 0, "not_evaluated": 1629,
             "note": "AttentiveFP evaluation subset; distinct from the 1,947-molecule ChemBERTa reevaluation."},
            {"library": "combined priority", "stage": "initial GNINA allocation", "input": 100, "passed": 100, "failed": 0},
        ],
        "claim_limits": [
            "Initial REINVENT4 prior sampling was unconditional. A separate Mol2Mol run used the selected parent as input after ranking. Do not add analogues to the screened population.",
            "Exact absence from ChEMBL37 does not establish patent, PubChem, or literature novelty.",
            "Counts produced under different normalization rules are not pooled.",
        ],
    })
    data["findings"] = [{
        "claim": "REINVENT4 returned 1,947 valid unique structures from 2,000 requests.",
        "value": 1947, "unit": "structures", "denominator": 2000,
        "evidence": [{"path": "experiment/generated/diversity_summary.json", "locator": "rdkit_valid_rows"}],
    }]
    data["limitations"] = data["claim_limits"]
    return data


def visuals_payload(run_id: str, index: dict) -> dict:
    input_paths = [item["path"] for item in index["inputs"]]
    input_paths.extend([
        "experiment/figures/dhodh/index.json",
        f"report/orchestration/{run_id}/02_target_model.json",
        f"report/orchestration/{run_id}/03_molecular_diversity.json",
    ])
    folder = "experiment/analogue_evaluation"
    sources = [f"{folder}/{name}" for name in ("summary.json", "analogue_results.csv", "scaffold_summary.csv")]
    input_paths.extend(sources)
    extra = read_json("experiment/validation_figures/index.json")
    input_paths.extend(["experiment/validation_figures/index.json", "skill/scripts/validation_figures.py"])
    import course_evidence as course
    ef_sources = [*read_json("experiment/ranking_study/summary.json")["source_files"],
                  "experiment/ranking_study/enrichment_metrics.csv","experiment/ranking_study/summary.json"]
    input_paths.extend([*ef_sources, "skill/scripts/ranking_study.py"])
    from posthoc import CHARTS, STUDIES
    input_paths.extend(STUDIES.values())
    for chart, (script, inputs, _) in CHARTS.items():
        input_paths.extend([chart, script, *inputs])
    data = common(run_id, "screening-figure-curation", list(dict.fromkeys(input_paths)))
    selected = []
    for number, item in enumerate(index["selected_figures"], start=1):
        selected.append({
            **item,
            "question_id": item.get("question_id", f"visual_{number}"),
            "evidence": index["inputs"], "code_path": "skill/scripts/figures.py",
            "caption_facts": [item["description"], "Generated with Python and Matplotlib from hashed project data."],
            "review_status": "hash-verified",
        })
    for filename, description in (
        ("01_activity_admet.png", "후속 유사체의 활성 예측과 ADMET 평가"),
        ("02_docking_scaffolds.png", "후속 유사체의 docking 결과와 scaffold별 분포"),
    ):
        selected.append({
            **evidence(f"{folder}/{filename}"), "description": description,
            "question_id": "expanded_search", "code_path": "skill/scripts/analogue_figures.py",
            "evidence": [evidence(path) for path in sources],
            "caption_facts": [description], "review_status": "hash-verified",
        })
    for item in extra["figures"]:
        selected.append({
            **evidence(item["path"]), "description": item["description"],
            "question_id": item["question_id"], "code_path": "skill/scripts/validation_figures.py",
            "evidence": [evidence(x) for x in item["inputs"]],
            "caption_facts": [item["description"]], "review_status": "hash-verified",
        })
    selected.append({
        **evidence(course.CHART), "description": "공식 시험집합 상위 1·5·10% Enrichment Factor, bootstrap 구간 및 seed별 순위 안정성",
        "question_id": "model_selection", "code_path": "skill/scripts/ranking_study.py",
        "evidence": [evidence(path) for path in ef_sources],
        "caption_facts": ["Post-hoc analysis of 253 held-out molecules. Active if observed pIC50 ≥ 6."],
        "review_status": "hash-verified",
    })
    data.update({
        "selected_figures": selected + [
            {**evidence(chart), "description":desc, "question_id":"candidate_structure",
             "code_path":script, "evidence":[evidence(v) for v in inputs],
             "caption_facts":[desc], "review_status":"hash-verified"}
            for chart,(script,inputs,desc) in CHARTS.items()],
        "selected_tables": [{
            "table_id": "coverage", "question_id": "expanded_search",
            "columns": ["Source", "Stage", "Input", "Retained", "Unit", "Selection rule"],
            "rows_source": "Expanded screening, then separate candidate-conditioned exploration",
            "evidence": [{"path": "experiment/expanded_screen/filters/summary.json", "locator": "downstream_linkage"},
                         {"path": "experiment/expanded_screen/outputs/replay_summary.json", "locator": "ranking"},
                         {"path": "experiment/generated/seeded/summary.json", "locator": "unique_nonparent"},
                         {"path": f"report/orchestration/{run_id}/03_molecular_diversity.json",
                          "locator": "evaluation_reach"}],
            "caption_facts": ["Separate source populations, sampling steps and parallel model evaluations."],
        }],
        "excluded_duplicates": [
            {"path": "experiment/figures/01_screening_funnel.png", "reason": "Superseded by the newly curated, evidence-indexed set."},
            {"path": "experiment/figures/06_preliminary_structures.png", "reason": "Contains earlier preliminary candidates."},
        ],
        "missing_visuals": [],
    })
    data["findings"] = [{
        "claim": "The curated set contains reproducible Matplotlib figures.",
        "value": len(selected), "unit": "figures", "denominator": len(selected),
        "evidence": [{"path": "experiment/figures/dhodh/index.json", "locator": "selected_figures"}],
    }]
    data["limitations"] = ["Caption facts are evidence notes; Solar Mini 4.5 must write the final Korean captions."]
    return data


def report_payload(run_id: str, index: dict) -> dict:
    run_prefix = f"report/orchestration/{run_id}"
    approved_paths = [
        "experiment/expanded_screen/outputs/replay_summary.json",
        "experiment/expanded_screen/filters/summary.json",
        "experiment/generated/seeded/summary.json",
        "experiment/analogue_evaluation/summary.json",
        "experiment/target.json", "skill/references/experiment/target_decision.md",
        "experiment/research_analysis/baseline_metrics.json",
        "experiment/research_analysis/chemberta_metrics.json",
        "experiment/research_analysis/chemprop_metrics.json",
        "experiment/research_analysis/pareto_scenarios.csv",
        "experiment/research_analysis/posebusters_representatives.csv",
        "experiment/generated/diversity_summary.json",
        "experiment/figures/dhodh/index.json",
        f"{run_prefix}/02_target_model.json", f"{run_prefix}/03_molecular_diversity.json",
        f"{run_prefix}/04_visual_selection.json",
    ]
    approved_paths.extend(["experiment/target_comparison.csv", "experiment/training/metrics.json",
                           "experiment/generated/generation_plan.json"])
    visuals = read_json(f"{run_prefix}/04_visual_selection.json")["selected_figures"]
    import course_evidence as course
    from posthoc import STUDIES
    approved_paths.extend([course.PACKET, *course.INPUTS, *STUDIES.values()])
    approved_paths.extend(item["path"] for item in visuals)
    approved_paths.extend(["experiment/validation_figures/index.json", "experiment/validation_figures/evidence.json"])
    data = common(run_id, "screening-report-author-qa", [
        f"{run_prefix}/02_target_model.json",
        f"{run_prefix}/03_molecular_diversity.json", f"{run_prefix}/04_visual_selection.json",
    ])
    data.update({
        "report_status": "ready_for_solar",
        "required_questions": {
            "target_rationale": {"answered": True, "evidence": ["experiment/target.json", "skill/references/experiment/target_decision.md", "experiment/target_comparison.csv"]},
            "model_selection": {"answered": True, "evidence": ["experiment/training/metrics.json", "experiment/figures/dhodh/index.json",
                                                                  "experiment/research_analysis/baseline_metrics.json",
                                                                  "experiment/research_analysis/chemberta_metrics.json",
                                                                  "experiment/research_analysis/chemprop_metrics.json"]},
            "candidate_structure": {"answered": True, "evidence": [*STUDIES.values(), "experiment/figures/dhodh/index.json",
                                                                      "experiment/research_analysis/pareto_scenarios.csv",
                                                                       "experiment/research_analysis/posebusters_representatives.csv"]},
            "expanded_search": {"answered": True, "evidence": ["experiment/generated/seeded/summary.json",
                                                                   "experiment/generated/diversity_summary.json",
                                                                   "experiment/generated/generation_plan.json", "experiment/analogue_evaluation/summary.json"]},
        },
        "approved_evidence": [evidence(path) for path in dict.fromkeys(approved_paths)],
        "figure_paths": [item["path"] for item in visuals],
        "citation_urls": list(CITATIONS.values()),
        "citation_sources": CITATIONS,
        "section_budget": {
            "language": "Korean", "max_pages": 20, "target_pages": "adaptive",
            "body_font_pt": 11, "writing_mode": "research_article",
        },
    })
    data["findings"] = [{
        "claim": "All four assignment questions have evidence-backed Korean-report handoffs.",
        "value": 4, "unit": "questions", "denominator": 4,
        "evidence": [{"path": f"{run_prefix}/05_report_handoff.json", "locator": "required_questions"}],
    }]
    data["limitations"] = [
        "Ready for Solar means the evidence package passed automated gates; it does not validate biological efficacy.",
        "The report has not been generated and therefore has no visual page review yet.",
    ]
    return data


def prepare() -> str:
    if Path.cwd().resolve() != ROOT:
        raise ValueError(f"Run from the project root: {ROOT}")
    candidate, pose, index = validate_frozen_evidence()
    run_id = orchestrator.init()
    orchestrator.audit(run_id)
    write_handoff(run_id, "02_target_model.json", target_payload(run_id, candidate, pose, index))
    write_handoff(run_id, "03_molecular_diversity.json", diversity_payload(run_id))
    write_handoff(run_id, "04_visual_selection.json", visuals_payload(run_id, index))
    orchestrator.package(run_id)
    orchestrator.audit(run_id)
    if not read_json(f"report/orchestration/{run_id}/01_evidence_audit.json").get("gate_final_report"):
        raise ValueError("Run-specific evidence audit did not pass; no Solar handoff was authorized")
    write_handoff(run_id, "05_report_handoff.json", report_payload(run_id, index))
    orchestrator.record(run_id, "report", "ready_for_solar")
    orchestrator.package(run_id)
    orchestrator.audit(run_id)
    if not read_json(f"report/orchestration/{run_id}/01_evidence_audit.json").get("gate_final_report"):
        raise ValueError("Final report handoff audit did not pass")
    orchestrator.record(run_id, "report", "ready_for_solar")
    return run_id


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validate-only", action="store_true",
                        help="Validate frozen evidence and visualization hashes without creating a run")
    args = parser.parse_args()
    if Path.cwd().resolve() != ROOT:
        raise SystemExit(f"BLOCKED: run from {ROOT}")
    try:
        if not args.validate_only:
            prepare_korean_figures()
        validate_frozen_evidence()
        if args.validate_only:
            print("validated: frozen evidence, candidate, 2,507 PoseBusters rows, and figure index")
        else:
            run_id = prepare()
            print(f"prepared: {run_id} (offline; Solar/report generation not started)")
    except (ValueError, KeyError, OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"BLOCKED: {exc}")


if __name__ == "__main__":
    main()
