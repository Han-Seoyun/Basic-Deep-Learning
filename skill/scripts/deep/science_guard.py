"""Data-driven scientific contract and report checks.

This module contains no report prose.  It turns the frozen numerical evidence
into a compact contract for Solar and checks the returned document against that
same contract.  The checks deliberately target errors that alter the study
population, candidate identity, statistical interpretation, or conclusion.
"""
from __future__ import annotations

import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re
from typing import Any


def _f(value: float, digits: int = 3) -> str:
    return f"{float(value):.{digits}f}"


def _raw_population_audit() -> dict[str, Any]:
    """Recalculate the small cross-file audit used in the writing contract."""
    experiment = Path(__file__).resolve().parents[3] / "experiment"

    def rows(relative: str) -> list[dict[str, str]]:
        with (experiment / relative).open(encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))

    pareto = rows("research_analysis/pareto_scenarios.csv")
    poses = rows("research_analysis/posebusters_representatives.csv")
    pose_by_state = {row["state_id"]: row for row in poses}
    checks = (
        "mol_pred_loaded", "mol_cond_loaded", "sanitization", "inchi_convertible",
        "all_atoms_connected", "no_radicals", "bond_lengths", "bond_angles",
        "internal_steric_clash", "aromatic_ring_flatness",
        "non-aromatic_ring_non-flatness", "double_bond_flatness", "internal_energy",
        "protein-ligand_maximum_distance", "minimum_distance_to_protein",
        "minimum_distance_to_organic_cofactors", "minimum_distance_to_inorganic_cofactors",
        "minimum_distance_to_waters", "volume_overlap_with_protein",
        "volume_overlap_with_organic_cofactors", "volume_overlap_with_inorganic_cofactors",
        "volume_overlap_with_waters",
    )
    if any(name not in poses[0] for name in checks) or len(pose_by_state) != len(poses):
        raise ValueError("PoseBusters audit schema or state_id uniqueness changed")
    best_states = [row["best_state_id"] for row in pareto]
    if len(set(best_states)) != len(best_states) or set(best_states) != set(pose_by_state):
        raise ValueError("PoseBusters and Pareto best-state populations are not one-to-one")
    try:
        joined = [(row, pose_by_state[row["best_state_id"]]) for row in pareto]
    except KeyError as exc:
        raise ValueError(f"PoseBusters best_state_id join failed: {exc}") from exc

    def all_22(row: dict[str, str]) -> bool:
        return all(row[name].strip().casefold() == "true" for name in checks)

    six_objective = [
        pair for pair in joined
        if pair[0]["front_activity_docking_admet"].strip().casefold() == "true"
    ]
    neighbors = rows("robustness/datasail_neighbors.csv")
    similarities = [float(row["max_similarity"]) for row in neighbors]
    redocking = rows("docking_controls/b5o_redocking.csv")
    if not similarities or sorted(int(row["seed"]) for row in redocking) != [17, 29, 43]:
        raise ValueError("DataSAIL or B5O control evidence is incomplete")
    return {
        "posebusters": {
            "join": "pareto_scenarios.best_state_id = posebusters_representatives.state_id",
            "checks_per_pose": len(checks),
            "all_pareto_parents": len(joined),
            "all_22_pass": sum(all_22(pose) for _, pose in joined),
            "six_objective_parents": len(six_objective),
            "six_objective_all_22_pass": sum(all_22(pose) for _, pose in six_objective),
        },
        "datasail": {
            "test_n": len(similarities),
            "definition": "mean of each test compound's maximum ECFP4 Tanimoto to training",
            "mean_test_max_similarity": _f(sum(similarities) / len(similarities), 6),
            "maximum_test_max_similarity": _f(max(similarities), 3),
            "count_ge_0_80": sum(value >= 0.80 for value in similarities),
        },
        "redocking": {
            "ligand": "B5O co-crystal ligand",
            "attribution": "seed-level B5O redocking controls; not candidate-compound RMSDs",
            "seed_RMSD_A": [
                {"seed": int(row["seed"]), "RMSD_A": _f(float(row["symmetry_corrected_RMSD_A"]), 3)}
                for row in redocking
            ],
        },
    }


def contract(extra: dict[str, Any], facts: dict[str, Any]) -> dict[str, Any]:
    """Build the single source of truth supplied to and checked after Solar."""
    screening = facts["screening"]
    candidate = facts["final_candidate"]
    scenarios = extra["research"]["scenarios"]
    gates = extra["research"]["ablation"]["gates"]
    sampling = extra["research"]["samplings_mean_3_seeds"]
    docking_scores = extra["diagnostics"]["docking_scores"]
    cv = {(r["protocol"], r["model"]): r for r in extra["independent_recalculation"]}
    calibration = extra["validation"]["conformal_90"]
    intervals = {r["id"]: r for r in extra["candidate_intervals"]}
    raw_audit = _raw_population_audit()
    if (raw_audit["posebusters"]["all_pareto_parents"] != screening["pareto_input_parents"]
            or raw_audit["posebusters"]["six_objective_parents"]
            != screening["pareto_sets"]["six_objective_pareto_set"]):
        raise ValueError("Raw PoseBusters join conflicts with frozen screening denominators")

    order = []
    for row in scenarios:
        order.append({
            "scope": row["scope"],
            "activity": row["activity"],
            "pareto_then_similarity": [row["pareto"], row["after"]],
            "similarity_then_pareto": [row["domain_first"], row["reverse"]],
            "selected_ids": row["after_ids"].split("|") if row["after_ids"] else [],
        })

    result = {
        "schema_version": 1,
        "definitions": {
            "pIC50": "-log10(IC50 in mol/L); equivalently 9-log10(IC50 in nM)",
            "pareto": "maximize activity, CNNaffinity and logS; minimize AMES, hERG and DILI",
        },
        "denominators": {
            "curated_all": extra["validation"]["development_n"] + extra["validation"]["official_test_n"],
            "development": extra["validation"]["development_n"],
            "test": extra["validation"]["official_test_n"],
            "activity_scored": screening["activity_prediction_rows"],
            "activity_gate": screening["activity_gate"]["retained"],
            "gnina_parents": screening["structure_preparation_parents"],
            "gnina_input_states": screening["docked_states"]["input"],
            "gnina_valid_states": screening["docked_states"]["valid"],
            "pareto_parents": screening["pareto_input_parents"],
            "six_objective": screening["pareto_sets"]["six_objective_pareto_set"],
        },
        "candidate": {
            "id": candidate["id"],
            "canonical_isomeric_SMILES": candidate["canonical_isomeric_SMILES"],
            "predictions": {k: _f(v, 4 if k in {"AttentiveFP_pIC50", "ExtraTrees_pIC50", "CNNaffinity", "nearest_train_Tanimoto"} else 3)
                            for k, v in candidate["predictions"].items()},
            "structure": candidate["RDKit_structure"],
        },
        "selection_order": order,
        "ablation": [{
            "gate": r["gate"], "screen": r["screen"], "test_selected": r["selected"],
            "TP": r["TP"], "precision": _f(100*r["precision"], 1),
            "recall": _f(100*r["recall"], 1),
        } for r in gates],
        "cross_validation": [
            {"protocol": p, "model": m, "n": cv[(p, m)]["n"],
             "pooled_RMSE": _f(cv[(p, m)]["pooled_RMSE"], 3)}
            for p in ("scaffold_5fold", "assay_component_5fold")
            for m in ("attentivefp_mean", "extratrees")
        ],
        "applicability": {
            "AttentiveFP": {"q90": _f(calibration["AttentiveFP ensemble"]["global_q90"], 3),
                            "coverage": _f(calibration["AttentiveFP ensemble"]["official_test_global_q90_coverage"]*100, 2)},
            "ExtraTrees": {"q90": _f(calibration["ECFP ExtraTrees"]["global_q90"], 3),
                           "coverage": _f(calibration["ECFP ExtraTrees"]["official_test_global_q90_coverage"]*100, 2)},
            "candidate_lower": {
                candidate["id"]: [_f(intervals[candidate["id"]]["attentivefp_lower90"], 3),
                                   _f(intervals[candidate["id"]]["extratrees_lower90"], 3)]
            },
            "activity_threshold": "pIC50 6.000; both candidate lower bounds are below it",
            "DataSAIL": raw_audit["datasail"],
            "interpretation": "empirical scaffold-OOF absolute-error range, not a validated domain boundary",
        },
        "population_audit": raw_audit["posebusters"],
        "docking_control": {
            "scope_n": extra["docking"]["n"], "high_n": extra["docking"]["high_n"],
            "low_n": extra["docking"]["low_n"],
            "AUROC": {k: _f(v["AUROC"], 4) for k, v in docking_scores.items()},
            "posebusters_pass": [extra["docking"]["posebusters"]["all_22_pass_n"],
                                  extra["docking"]["posebusters"]["n"]],
            "redocking_RMSD_A": [_f(v, 3) for v in extra["docking"]["redocking"]["rmsd_A"]],
            "redocking_attribution": raw_audit["redocking"],
            "interpretation": "on the fixed balanced extreme panel, adding CNNaffinity rank lowered AUROC from 0.9550 to 0.9275",
        },
        "generation_comparison": {
            "budget": "512 requests x 3 seeds per method",
            "prior": {"IntDiv": _f(sampling["prior"]["IntDiv"], 3),
                      "parent_similarity": _f(sampling["prior"]["parent_similarity"], 3)},
            "Mol2Mol": {"IntDiv": _f(sampling["mol2mol"]["IntDiv"], 3),
                        "parent_similarity": _f(sampling["mol2mol"]["parent_similarity"], 3)},
        },
        "conclusion_invariants": {
            "priority": candidate["id"], "six_objective": 433, "similarity_hits": 1,
            "analogue_flow": [262, 81, 65, 7],
            "sensitivity": "the priority changes with the activity objective and the candidate count changes with filter order",
        },
    }


    labels = {"AttentiveFP":"AttentiveFP","ExtraTrees":"ExtraTrees","minimum":"최솟값","mean":"평균",
              "both":"두 모델","both_gap":"두 모델 + 차이"}
    comparison = extra['research']['candidates']
    if comparison[0]['id'] != candidate['id'] or comparison[0]['canonical_smiles'] != candidate['canonical_isomeric_SMILES']:
        raise ValueError('Cross-file priority conflict')
    result["required_tables"] = [
        dict(columns=["ID","AttentiveFP pIC50","ExtraTrees pIC50","CNNscore","CNNaffinity","Tanimoto"],
             rows=[[x["id"],_f(x["gnn_pIC50_mean"],4),_f(x["ecfp_extratrees_pIC50"],4),
                    _f(x["best_CNNscore"]),_f(x["best_CNNaffinity"],4),_f(x["nearest_train_tanimoto"],4)]
                   for x in comparison]),
        dict(columns=["활성 목적","최초 Pareto→유사도","최초 유사도→Pareto","후속 Pareto→유사도","후속 유사도→Pareto"],
             rows=[[labels[m], *["→".join(map(str,next(x for x in order if x['scope']==scope and x['activity']==m)[key]))
                               for scope in ("initial","followup") for key in ("pareto_then_similarity","similarity_then_pareto")]]
                   for m in ("AttentiveFP","ExtraTrees","mean","minimum")]),
        dict(columns=["활성 기준","라이브러리","시험 선별","TP","Precision (%)","Recall (%)"],
             rows=[[labels[x["gate"]], x["screen"],x["test_selected"],x["TP"],x["precision"],x["recall"]]
                   for x in result["ablation"]]),
        dict(columns=["대조군 순위 지표","AUROC"],
             rows=[[label,result["docking_control"]["AUROC"][key]] for key,label in (
                 ("CNNscore","CNNscore"),("CNNaffinity","CNNaffinity"),("gnn_mean","AttentiveFP"),
                 ("ecfp_extratrees","ExtraTrees"),("rank_mean_activity","활성 순위 평균"),
                 ("rank_plus_docking","활성 순위 + CNNaffinity"))])
    ]
    return result


def _plain(text: str) -> str:
    return re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", str(text)).replace("−", "-")


def _sentences(blocks: list[tuple[str, str]]) -> list[tuple[str, str]]:
    return [(loc, sent.strip()) for loc, text in blocks
            for sent in re.split(r"(?<=[.!?])\s+|\n+", _plain(text)) if sent.strip()]


def _number(value: Any) -> Decimal | None:
    try:
        return Decimal(str(value).strip().replace(",", "").replace("%", ""))
    except InvalidOperation:
        return None


def _close(actual: Any, expected: Any, tolerance: str = "0.0006") -> bool:
    a, e = _number(actual), _number(expected)
    return a is not None and e is not None and abs(a-e) <= Decimal(tolerance)


def _table_rows(sections: list[dict[str, Any]]) -> list[tuple[list[str], list[Any]]]:
    return [(list(map(str, table["columns"])), row)
            for section in sections[:-1] for table in section.get("tables", [])
            for row in table.get("rows", [])]


def _candidate_table(contract_data: dict[str, Any], sections: list[dict[str, Any]], errors: list[str]) -> None:
    wanted = contract_data["candidate"]
    matches = [(cols, row) for cols, row in _table_rows(sections)
               if row and str(row[0]).strip() == wanted["id"]]
    if not matches:
        errors.append("과학 계약 — 최종 후보 ID와 예측값을 연결한 표 행 누락")
        return
    aliases = {
        "AttentiveFP_pIC50": r"AttentiveFP.*pIC50", "ExtraTrees_pIC50": r"ExtraTrees.*pIC50",
        "CNNscore": r"CNNscore", "CNNaffinity": r"CNNaffinity",
        "nearest_train_Tanimoto": r"Tanimoto",
    }
    cols, row = max(matches, key=lambda x: len(x[0]))
    for key, pattern in aliases.items():
        positions = [i for i, col in enumerate(cols) if re.search(pattern, col, re.I)]
        if positions and not _close(row[positions[0]], wanted["predictions"][key], "0.0006"):
            errors.append(f"과학 계약 — {wanted['id']} {key} 표 값 불일치")


def _required_number(body: str, patterns: list[str], value: Any, label: str,
                     errors: list[str], digits: int = 80) -> None:
    number = re.escape(str(value).replace(",", ""))
    for pattern in patterns:
        if re.search(rf"(?:{pattern}).{{0,{digits}}}(?<!\d){number}(?!\d)|(?<!\d){number}(?!\d).{{0,{digits}}}(?:{pattern})",
                     body, re.I | re.S):
            return
    errors.append("과학 계약 — 필수 근거 누락 또는 수치 연결 오류: " + label)


def _has_stage_count(sentences: list[tuple[str, str]], value: Any,
                     patterns: list[str]) -> bool:
    number = re.escape(str(value).replace(",", ""))
    return any(
        re.search(rf"(?<!\d){number}(?!\d)", sent)
        and any(re.search(pattern, sent, re.I) for pattern in patterns)
        for _, sent in sentences
    )


def _check_generation_metrics(body: str, sections: list[dict[str, Any]],
                              comparison: dict[str, Any], errors: list[str]) -> None:
    """Accept the pinned comparison figure while rejecting explicit wrong prose."""
    figure_path = "experiment/validation_figures/matched_sampling.png"
    registered = sum(
        figure.get("path") == figure_path
        for section in sections[:-1]
        for figure in section.get("figures", [])
    ) == 1
    aliases = {
        "IntDiv": r"IntDiv|내부\s*다양성",
        "parent_similarity": r"모화합물(?:\s*평균)?\s*유사도|parent[\s_]*similarity",
    }
    method_pattern = re.compile(r"\bprior(?![a-z])|Mol2Mol", re.I)
    metric_pattern = re.compile("|".join(f"(?P<{key}>{pattern})" for key,pattern in aliases.items()), re.I)

    def compare(method, metric, number):
        expected = comparison[method][metric]
        if not _close(number, expected):
            errors.append(f"과학 계약 — {method} {metric} 수치 불일치. 기준 {expected}")

    for sentence in re.split(r"(?<=[.!?])\s+|\n+", body):
        metrics = list(metric_pattern.finditer(sentence))
        method_order = []
        previous_metric_end = 0
        for index, metric in enumerate(metrics):
            next_metric_start = metrics[index + 1].start() if index + 1 < len(metrics) else len(sentence)
            segment = sentence[previous_metric_end:next_metric_start]
            metric_offset = metric.end() - previous_metric_end
            values = re.findall(r"(?<![\d.])0\.\d+(?!\d)", segment[metric_offset:])
            labels = [label for label in method_pattern.finditer(segment)
                      if label.start() < metric_offset
                      or re.search(r"(?<![\d.])0\.\d+(?!\d)", segment[label.end():])]
            methods = ["prior" if label.group().lower() == "prior" else "Mol2Mol"
                       for label in labels]
            methods = list(dict.fromkeys(methods))
            if methods:
                method_order = methods
            if values and method_order:
                if len(method_order) == 1:
                    compare(method_order[0], metric.lastgroup, values[0])
                elif len(values) >= len(method_order):
                    for method, value in zip(method_order, values):
                        compare(method, metric.lastgroup, value)
            previous_metric_end = metric.end()
    if registered:
        return
    for method in ("prior", "Mol2Mol"):
        for metric, metric_pattern in aliases.items():
            _required_number(
                body, [method, metric_pattern], comparison[method][metric],
                f"{method} {metric}", errors, 120,
            )


def check(blocks: list[tuple[str, str]], sections: list[dict[str, Any]],
          facts: dict[str, Any], errors: list[str]) -> None:
    """Append deterministic scientific errors to ``errors``."""
    c = facts.get("science_contract")
    if not c:
        errors.append("과학 계약 — science_contract 누락")
        return
    body = _plain("\n".join(text for _, text in blocks))
    sentences = _sentences(blocks)
    d = c["denominators"]

    # Definition and population identities.
    if not (re.search(r"pIC50.{0,60}-\s*log10.{0,35}(?:mol/?L|(?<![a-zA-Z])M\b)", body, re.I)
            or re.search(r"pIC50.{0,60}9\s*[-−]\s*log10.{0,30}nM", body, re.I)):
        errors.append("과학 계약 — pIC50 단위를 M 또는 9-log10(nM)로 정의")
    for loc, sent in sentences:
        if re.search(r"IC50\s*\(nM\).{0,20}(?:음의\s*로그|-?log)", sent, re.I):
            errors.append(loc + " — pIC50 nM 정의 오류")
        if re.search(r"2596\s*개?(?:(?!2509).){0,30}(?:GNINA|docking)|(?:GNINA|docking)(?:(?!2509).){0,30}2596\s*개?", sent, re.I):
            errors.append(loc + " — 활성 gate 2,596개와 GNINA 2,509개 혼동")
        if re.search(r"1649\s*개?(?:(?!1179).){0,20}(?:로|을)(?:(?!1179).){0,15}학습", sent, re.I):
            errors.append(loc + " — 전체 1,649개와 실제 학습 1,179개 혼동")
        # Docking was attempted for 2,509 prepared parents.  The 2,507 count is
        # the parent-level population with valid docking states that entered
        # Pareto analysis, not the docking input population.
        if (re.search(r"(?<!\d)2507(?!\d).{0,55}(?:GNINA|docking).{0,20}(?:대상|입력|사용)", sent, re.I)
                and not re.search(r"유효\s*(?:GNINA|docking)\s*(?:결과|상태)", sent, re.I)):
            errors.append(loc + " — docking 입력 2,509개와 유효 Pareto 입력 2,507개 단계 구분")
        if re.search(r"(?<!\d)433(?!\d)\s*개?\s*(?:모화합물|화합물|구조|분자|후보)?\s*(?:중|중에서|of).{0,60}(?<!\d)2208(?!\d)|(?<!\d)2208(?!\d)\s*/\s*(?<!\d)433(?!\d)", sent, re.I):
            errors.append(loc + " — PoseBusters 전체와 six-objective Pareto 부분집합 분모 혼동")
        if re.search(r"(?<!\d)362(?!\d)\s*/\s*(?<!\d)2507(?!\d)", sent):
            errors.append(loc + " — 362개는 six-objective Pareto 433개의 PoseBusters 통과 부분집합")
    if not _has_stage_count(
        sentences, d["gnina_parents"],
        [r"GNINA|docking", r"(?:3D|3차원|구조).{0,24}(?:준비|전처리)", r"prepared.{0,20}(?:parent|compound)"],
    ):
        errors.append("과학 계약 — 필수 근거 누락 또는 수치 연결 오류: GNINA 모화합물 2,509개")
    _required_number(
        body,
        [r"유효.{0,12}모화합물", r"Pareto.{0,12}입력",
         r"모화합물.{0,55}(?:Pareto|유래)"],
        d["pareto_parents"], "유효 모화합물 2,507개", errors,
    )

    # Candidate identity, attribution, and structure.
    _candidate_table(c, sections, errors)
    cand = c["candidate"]
    if cand["canonical_isomeric_SMILES"] not in body:
        errors.append("과학 계약 — 최종 후보 canonical isomeric SMILES 누락 또는 변경")
    if re.search(r"(?:furo|퓨로|푸로|퓨란\s*고리|산소.{0,8}(?:융합|헤테로).{0,8}고리)", body, re.I):
        errors.append("과학 계약 — RDKit에서 확인되지 않은 산소 포함 융합 고리 해석")
    for pattern, label in [(r"fluorophenoxy|플루오로페녹시|fluoro.?phenoxy", "fluorophenoxy group"),
                           (r"입체중심|stereocenter|chiral", "입체중심 1개"),
                           (r"질소\s*3개|3개의?\s*질소|nitrogen.{0,8}3", "고리 질소 3개")]:
        if not re.search(pattern, body, re.I):
            errors.append("과학 계약 — 후보 구조 해석 누락: " + label)

    # Match ordered cells including each intermediate/final count, not numbers found nearby.
    tables = [t for s in sections[:-1] for t in s.get('tables',[])]
    def norm(value):
        return re.sub(r"\s+", "", _plain(value)).casefold()
    for template in c['required_tables']:
        cols=template['columns']
        matches=[t for t in tables if list(map(norm,t['columns']))==list(map(norm,cols))]
        if len(matches)!=1 or len(matches[0]['rows'])!=len(template['rows']):
            errors.append(f"필수 비교 표의 열·행 수 또는 중복 확인 {cols}")
            continue
        for row,expected in zip(matches[0]['rows'],template['rows']):
            if list(map(norm,row))!=list(map(norm,expected)):
                errors.append(f"{cols[0]} 표 셀·순서·정밀도 오류. 기준 {expected}")
    narrative=" ".join(x for s in sections[:-1] for x in s["paragraphs"]+
                       [f["interpretation"] for f in s.get("figures",[])])
    if not re.search(r"(?:docking|CNNaffinity|활성 순위).{0,120}(?:하락|낮아|떨어|감소|낮았)", narrative,re.I):
        errors.append("과학 계약 — 고정 40개 패널에서 docking 추가 후 AUROC 하락 해석 누락")
    _required_number(body, [r"PoseBusters"], "37", "대조군 및 후보 PoseBusters 37/42", errors)
    _required_number(body, [r"PoseBusters"], "42", "대조군 및 후보 PoseBusters 37/42", errors)

    # CV, empirical error range and matched-generation numbers.
    for row in c["cross_validation"]:
        labels = [row["model"].replace("_mean", ""), row["protocol"].replace("_", r".{0,15}")]
        _required_number(body, labels, row["pooled_RMSE"],
                         f"{row['protocol']} {row['model']} RMSE", errors, 140)
    _check_generation_metrics(body, sections, c["generation_comparison"], errors)

    # Reject statistical interpretations that the saved design cannot support.
    for loc, sent in sentences:
        # The two candidate lower limits are 4.932 and 4.921, so neither
        # exceeds the activity threshold pIC50 6.  Keep this directional check
        # sentence-local to avoid coupling unrelated values elsewhere.
        if (re.search(r"(?:lower|하한|하한값)", sent, re.I)
                and ("4.932" in sent or "4.921" in sent)
                and re.search(r"(?<!\d)6(?:\.0+)?(?!\d)", sent)
                and re.search(r"(?:상회|초과|높|above|exceed|greater)", sent, re.I)
                and not re.search(r"(?:않|아니|below|미만|하회|낮|\bnot\b)", sent, re.I)):
            errors.append(loc + " — 후보 q90 하한 4.932/4.921은 pIC50 6보다 낮음")
        # DataSAIL stores a maximum similarity for each test compound; 0.723161
        # is the mean of those per-compound maxima, while their maximum is 1.0.
        if (re.search(r"(?<!\d)0\.723(?:161)?(?!\d)", sent)
                and any(re.search(r"(?:최대값|최댓값|전체\s*최대|최대\s*유사도|maximum|overall\s+max)", clause, re.I)
                        and not re.search(r"(?:평균|mean|average)", clause, re.I)
                        for clause in re.split(r"[,;]\s*|(?:반면|무작위)", sent) if "0.723" in clause)):
            errors.append(loc + " — DataSAIL 0.723161은 test별 최대 유사도의 평균이며 전체 최댓값은 1.0")
        if re.search(r"B5O|redocking",sent,re.I):
            expected={str(r['seed']):r['RMSD_A'] for r in c['docking_control']['redocking_attribution']['seed_RMSD_A']}
            for m in re.finditer(r"(?:seed|시드)\s*[:=]?\s*(17|29|43)(?:의|에서|은|는|번)?\s*(?:RMSD[는은]?)?\s*[:=]?\s*(\d+\.\d+)\s*Å",sent,re.I):
                if not _close(m[2],expected[m[1]]):
                    errors.append(loc+" — B5O seed "+m[1]+" RMSD 기준 "+expected[m[1]]+" Å")
        # All three RMSDs are seed replicates of the B5O co-crystal ligand.
        # They must not be presented as RMSDs measured for screened compounds.
        if ((re.search(r"redocking|RMSD",sent,re.I) and re.search(
                    r"CHEMBL(?:4931814|5952135)(?:_s\d+)?(?:은|는|의|에서|:|=|\s){1,8}(?:0\.916|0\.601|0\.881)\s*(?:Å|A\b)",sent,re.I))
                or re.search(r"CHEMBL(?:4931814|5952135).{0,70}(?:redocking|RMSD).{0,35}(?:0\.916|0\.601|0\.881)", sent, re.I)
                or re.search(r"CHEMBL(?:4931814|5952135).{0,70}(?:0\.916|0\.601|0\.881).{0,35}(?:redocking|RMSD)", sent, re.I)) \
                and not re.search(r"(?:아니|없|not\s+(?:a|the)?\s*candidate|not\s+measured)", sent, re.I):
            errors.append(loc + " — 0.916/0.601/0.881 Å는 B5O seed별 redocking RMSD이며 후보 물질 값이 아님")
        if re.search(r"유사도.{0,40}(?:낮아질수록|감소할수록).{0,40}RMSE.{0,20}(?:상승|증가)|RMSE.{0,40}(?:유사도).{0,20}(?:단조|일관)", sent, re.I):
            errors.append(loc + " — 유사도 bin별 RMSE는 단조 추세가 아님")
        assay_leakage_claim = re.search(
            r"assay.{0,70}(?:누출|leakage).{0,25}(?:입증|확인|증명)", sent, re.I
        )
        assay_leakage_denied = re.match(
            r"(?:하지(?:는)?\s*(?:않|못)|된\s*것이\s*아니|했다고\s*볼\s*수\s*없)",
            sent[assay_leakage_claim.end():] if assay_leakage_claim else "", re.I
        )
        assay_causal_claim = re.search(
            r"(?:차이|성능\s*(?:저하|상승)).{0,90}"
            r"(?:assay.{0,35})?(?:정보\s*전달|공유\s*분자).{0,35}"
            r"(?:차단|제거|방지).{0,18}(?:결과|때문|원인)", sent, re.I
        )
        if (assay_leakage_claim and not assay_leakage_denied) or assay_causal_claim:
            errors.append(loc + " — assay 분할 비교는 분할 변경에 따른 일반화 성능 민감도로 해석")
        if re.search(r"redocking.{0,50}(?:protocol|프로토콜).{0,25}(?:재현성).{0,15}(?:확인|입증|검증)", sent, re.I):
            errors.append(loc + " — 세 seed redocking은 pose recovery consistency로 해석")
        if re.search(r"90\s*%.{0,20}(?:신뢰구간|confidence interval)", sent, re.I):
            errors.append(loc + " — scaffold OOF 범위는 경험적 절대오차 범위")
        if re.search(r"(?:0\.9550?|0\.9275).{0,80}(?:전체|일반).{0,20}(?:적중률|성능)", sent, re.I):
            errors.append(loc + " — 극단 표집 40개 대조군을 전체 적중률로 일반화")

    for loc,sent in sentences:
        if re.search(r"CHEMBL5952135.{0,16}(?:최종|최초|주)\s*(?:우선\s*)?후보로\s*선정",sent) and not re.search("교체|변경|대안|바꾸|경우",sent):
            errors.append(loc+" — CHEMBL5952135는 사후 비교 대상")
        if re.search(r"(?:입체중심|stereocenter)\s*[2-9]개|고리 질소\s*[124-9]개",sent,re.I) and "CHEMBL4931814" in sent:
            errors.append(loc+" — 주 후보의 입체중심 및 질소 원자 수 오류")
        if re.search(
            r"(?:선별|적용)\s*순서.{0,35}(?:"
            r"차이.{0,8}크지\s*않|영향.{0,8}없|"
            r"(?:결과|후보\s*수|통과\s*수|효과).{0,12}(?:같|동일))",
            re.sub(r"(?:표|그림)\s*\d+\s*(?:와|과)\s*같", "", sent),
        ):
            errors.append(loc+" — 선별 순서 효과는 최초 1개 대 15~16개")
    # The conclusion cannot silently change the frozen decision.
    conclusion = _plain(" ".join(sections[-2].get("paragraphs", [])))
    inv = c["conclusion_invariants"]
    for value, label in [(inv["priority"], "최종 후보"), (inv["six_objective"], "Pareto 433개"),
                         (inv["similarity_hits"], "유사도 적용 후 1개"),
                         (262, "유사체 262개"), (81, "공동 통과 81개"),
                         (65, "후속 Pareto 65개"), (7, "최종 유사체 7개")]:
        if not re.search(rf"(?<!\d){re.escape(str(value))}(?!\d)", conclusion):
            errors.append("과학 계약 — 결론 불변값 누락: " + label)
    # A control-group count or a generic "order affected results" is not evidence
    # for screening sensitivity. Counts may be reported before the explanation.
    changes = r"달라|달랐|바뀌|바뀐|바뀌었|변경|변화|영향|차이|좌우|민감|변했|달리|changed?|differ|affect"
    objective = r"(?:목적|objective)"
    order = r"(?:순서|선적용|먼저|유사도.{0,12}우선|filter order|similarity.first)"
    def linked(a, b):
        return any(re.search(a, line, re.I) and re.search(b, line, re.I)
                   for line in re.split(r"(?<=[.!?])\s+|\n+", conclusion))
    objective_effect = linked(objective, changes) or linked(
        objective, r"바꾸(?:면|었을 때).{0,60}(?:CHEMBL\d+|대안|우선 후보)")
    if not (objective_effect
            and linked(order, r"(?:유사도|후보\s*(?:수|개수)|similarity|candidate counts?)")
            and linked(order, changes+r"|(?<!\d)(?:15|16)(?!\d)")):
        errors.append("과학 계약 — 결론에 목적 및 선별 순서 민감도 누락")

