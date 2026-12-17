"""Deterministic citation-to-claim checks for the DHODH report.

The guard does not decide whether a paper proves a project result.  It enforces
the narrower, auditable contract that each external method/background claim is
paired with its primary source and that project measurements are described as
the project's own results.
"""
from __future__ import annotations

import json
import re


# key in prepare_analysis.CITATIONS, trigger in report text, title fragment
PRIMARY_RULES = (
    ("ChEMBL 37 release — 2,921,148 distinct compounds", r"ChEMBL\s*37|2,?921,?148", r"ChEMBL\s*37|2,?921,?148"),
    ("ChEMBL pChEMBL and pIC50 molar definition", r"pIC50.{0,70}(?:log10|molar|mol/L|nmol|nM)", r"ChEMBL|pChEMBL|pIC50"),
    ("Sykes et al. (2016), DHODH inhibition overcomes differentiation blockade in AML", r"AML.{0,100}DHODH|DHODH.{0,100}(?:AML|분화)", r"Sykes|differentiation|분화"),
    ("RCSB PDB 6J3B", r"6J3B", r"6J3B"),
    ("Zeng et al. (2019), human DHODH inhibitors and crystallographic binding mode", r"B5O|redocking|crystallographic binding|결정학적 결합", r"Zeng|crystallographic|결정학적"),
    ("AttentiveFP (Xiong et al.)", r"AttentiveFP", r"AttentiveFP|Xiong"),
    ("ADMET-AI (Swanson et al.)", r"ADMET-AI", r"ADMET-AI|Swanson"),
    ("ExtraTrees", r"ExtraTrees", r"ExtraTrees"),
    ("ChemBERTa", r"ChemBERTa", r"ChemBERTa"),
    ("Chemprop D-MPNN (Heid et al., 2024)", r"Chemprop|D-MPNN", r"Chemprop|Heid|D-MPNN"),
    ("GNINA (McNutt et al.)", r"GNINA|CNNaffinity|CNNscore", r"GNINA|McNutt"),
    ("PoseBusters physical plausibility checks (Buttenschoen et al., 2024)", r"PoseBusters", r"PoseBusters|Buttenschoen"),
    ("DataSAIL", r"DataSAIL", r"DataSAIL|Joeres"),
    ("REINVENT4", r"REINVENT4|Mol2Mol", r"REINVENT4"),
    ("MOSES molecular generation benchmark and IntDiv metric", r"MOSES|IntDiv", r"MOSES|Polykovskiy|IntDiv"),
    ("ProLIF interaction fingerprints (Bouysset and Fiorucci, 2021)", r"ProLIF", r"ProLIF|Bouysset|Fiorucci"),
    ("ChEMBL Structure Pipeline (Bento et al., 2020)", r"ChEMBL[ _-]+Structure[ _-]+Pipeline|Bento.{0,35}(?:structure standardi[sz]|구조 표준화)", r"Bento|structure curation|구조.*curation"),
    ("JNJ-74856665 phase 1 AML/MDS (2025)", r"JNJ-74856665", r"JNJ-74856665|phase\s*1|1상"),
)


ATTRIBUTION_LIMITS = (
    (r"(?:PDB|6J3B).{0,90}(?:1,?649|462).{0,30}(?:구조|scaffold)",
     "PDB 자료를 자체 정제 건수의 출처로 사용하지 말 것"),
    (r"PoseBusters.{0,80}(?:활성|affinity|친화도)(?:을|를|이|가|은|는)?\s*(?:확정|검증|입증)(?!\s*이?\s*(?:아니|아닌))",
     "PoseBusters는 pose의 화학·기하 타당성 검사로 한정할 것"),
    (r"GNINA.{0,80}(?:효능|활성)(?:을|를|이|가|은|는)?\s*(?:확정|입증|검증)(?!\s*이?\s*(?:아니|아닌))",
     "GNINA 점수를 생화학적 효능의 확정 근거로 쓰지 말 것"),
    (r"DataSAIL(?:(?!GroupKFold).){0,100}(?:분할했|분할을 수행|5[- ]?fold).{0,30}(?:학습|검증)",
     "이번 학습 분할은 GroupKFold이며 DataSAIL은 유사도 진단으로 구분할 것"),
    (r"DataSAIL(?:에서|로|의|에\s*따라|을?\s*근거로|을?\s*이용해|을?\s*기반으로|이\s*제시한)(?:(?!진단|자체|본 연구|이 연구).){0,70}(?:0\.40(?!\d)|40\s*%).{0,40}(?:기준|임계|threshold|결정|설정|도출|따랐)",
     "Tanimoto 0.40은 프로젝트의 탐색 기준이며 DataSAIL에서 도출한 임계값으로 귀속하지 말 것"),
    (r"DataSAIL(?:로|[을를] 사용해|[을를] 이용해|에 따라|가)(?:(?!진단|GroupKFold).){0,70}(?:scaffold|assay|학습|검증|train|test).{0,35}(?:분할|split)(?:을|을? 수행|했|하|으로)",
     "실제 scaffold·assay 분할은 GroupKFold이며 DataSAIL은 유사도 누출 진단으로 한정할 것"),
    (r"JNJ-74856665.{0,100}CHEMBL4931814.{0,60}(?:효능|활성|안전성)",
     "JNJ-74856665 임상 결과를 CHEMBL4931814의 효능·안전성 근거로 연결하지 말 것"),
    (r"(?:논문|문헌).{0,50}(?:RMSE|AUROC|9,?693|15,?901|2,?596)",
     "프로젝트 계산값은 자체 실험 결과로 귀속하고 방법 논문의 결과와 분리할 것"),
)


def _reference_index(refs: list[str]) -> dict[str, tuple[int, str]]:
    out = {}
    for i, ref in enumerate(refs, 1):
        match = re.fullmatch(r"\[(\d+)\]\s+(.+?)\s+(https?://\S+)", ref.strip())
        if match and int(match.group(1)) == i:
            out[match.group(3)] = (i, match.group(2))
    return out


def _citation_numbers(text: str) -> set[int]:
    return {int(number) for group in re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", text)
            for number in group.split(",")}


def instructions(citations: dict[str, str], course: dict | None = None) -> str:
    """Return a compact, machine-derived contract for the Solar request."""
    rows = []
    for key, trigger, _ in PRIMARY_RULES:
        if key in citations:
            rows.append({"claim_or_method": key, "primary_source": citations[key]})
    course_scope = ""
    if course:
        threshold = course.get("claim_scopes", {}).get("threshold")
        if threshold:
            course_scope = (
                " course_evidence의 범위 계약에 따라 Tanimoto 0.40은 프로젝트의 탐색 기준으로, "
                "DataSAIL은 similarity leakage 진단으로, 실제 분할은 GroupKFold로 귀속한다."
            )
    return (
        "\n서지·주장 연결 계약\n"
        "외부 배경과 방법 설명은 아래 primary_source를 같은 문단에서 인용한다. "
        "GitHub는 사용 구현·버전 근거에만 추가한다. 프로젝트의 RMSE, AUROC, 후보 수, "
        "예측값은 저장 실험의 자체 결과로 서술하고 논문이 산출한 값처럼 표현하지 않는다. "
        "PDB는 구조·리간드·해상도, PoseBusters는 pose 타당성, GNINA는 docking score, "
        "DataSAIL은 이번 프로젝트의 유사도 진단 범위에만 연결한다." + course_scope + " 참고문헌 제목은 축약어만 "
        "쓰지 말고 저자·방법 또는 실제 논문 제목을 식별할 수 있게 쓴다.\n"
        + json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
    )


def check(blocks: list[tuple[str, str]], sections: list[dict],
          citations: dict[str, str], errors: list[str]) -> None:
    """Append actionable errors without mutating authored content."""
    refs = sections[-1].get("paragraphs", []) if sections else []
    index = _reference_index(refs)
    authored = [(where, text) for where, text in blocks
                if where != "제목"]
    body = "\n".join(text for _, text in authored)

    for key, trigger, title_pattern in PRIMARY_RULES:
        if key not in citations or not any(re.search(trigger,t,re.I) for _,t in authored):
            continue
        locations=[where for where,text in authored if re.search(trigger,text,re.I)]
        location=next((v for v in locations if '문단' in v),locations[0])
        url = citations[key]
        entry = index.get(url)
        if not entry:
            errors.append(f"{location} — primary source 참고문헌 누락 — {key}")
            continue
        number, label = entry
        if not re.search(title_pattern, label, re.I):
            errors.append(f"참고문헌 자료명 식별 불가 — {key}")
        claim_paragraphs = [text for _, text in authored if re.search(trigger, text, re.I | re.S)]
        if not any(number in _citation_numbers(text) for text in claim_paragraphs):
            cited_elsewhere = sorted(set().union(*(_citation_numbers(text) for text in claim_paragraphs)))
            if cited_elsewhere:
                errors.append(
                    f"{location} — 잘못된 source 인용 — {key}: primary source [{number}] 필요; "
                    f"현재 {cited_elsewhere}")
            else:
                errors.append(f"{location} — 주장에 primary source 인용 누락 — {key}: [{number}] 필요")

    for pattern, message in ATTRIBUTION_LIMITS:
        for where, text in authored:
            if any(re.search(pattern,s,re.I) for s in re.split(r"(?<=[.!?])\s+",text)):
                errors.append(f"{where} — {message}")
                break

    # Scientific method claims must never rely on a repository citation alone.
    implementation_pairs = {
        "Chemprop D-MPNN (Heid et al., 2024)": "Chemprop implementation",
        "PoseBusters physical plausibility checks (Buttenschoen et al., 2024)": "PoseBusters implementation",
        "DataSAIL": "DataSAIL implementation",
        "MOSES molecular generation benchmark and IntDiv metric": "MOSES implementation",
        "ProLIF interaction fingerprints (Bouysset and Fiorucci, 2021)": "ProLIF implementation",
        "ChEMBL Structure Pipeline (Bento et al., 2020)": "ChEMBL Structure Pipeline implementation",
    }
    for paper, implementation in implementation_pairs.items():
        if paper in citations and implementation in citations:
            impl = index.get(citations[implementation])
            primary = index.get(citations[paper])
            if impl and not primary:
                errors.append(f"구현 저장소만 인용됨 — primary source 추가: {paper}")

