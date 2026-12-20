"""Check the same quantitative columns before requesting and after receiving Solar output."""
import json
import re
from decimal import Decimal


def _guard(name):
    import importlib.util
    from pathlib import Path
    spec=importlib.util.spec_from_file_location(name,Path(__file__).with_name(name+'.py'))
    obj=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


def evidence_tables(facts):
    s = facts["screening"]
    p = facts["initial_REINVENT_prior"]
    a = facts["post_selection_Mol2Mol"]
    criteria = s["filter_criteria"]
    bounds = (
        f'MW {criteria["MW"][0]:g}–{criteria["MW"][1]:g}, '
        f'logP {criteria["logP"][0]:g}–{criteria["logP"][1]:g}, '
        f'HBA ≤ {criteria["HBA_max"]}, HBD ≤ {criteria["HBD_max"]}, '
        f'TPSA ≤ {criteria["TPSA_max"]:g}, logS ≥ {criteria["logS_min"]:g}, '
        f'AMES < {criteria["AMES_max_exclusive"]:g}, '
        f'hERG < {criteria["hERG_max_exclusive"]:g}, DILI < {criteria["DILI_max_exclusive"]:g}'
    )
    screen = [
        ["ChEMBL 37 고유 화합물 통계", s["chembl_catalog_unique_compounds"], "ChEMBL 37 등록 통계"],
        ["ChEMBL 처리 입력 행", s["chembl_processed_rows"], "ADMET 입력 행"],
        ["ChEMBL 예측 성공 행", s["chembl_prediction_success_rows"], "ADMET 예측 성공"],
        ["ChEMBL 예측 실패 행", s["chembl_prediction_failed_rows"], "입력 또는 예측 실패"],
        ["REINVENT4 생성 요청", p["requested"], "unconditional prior 요청"],
        ["REINVENT4 유효 고유 구조", p["valid_unique"], "RDKit 유효·고유 구조"],
        ["확대 입력", s["expanded_input_rows"], "ChEMBL 처리 입력 + REINVENT4 유효 구조"],
        ["확대 필터 통과 ChEMBL", s["filter_pass"]["ChEMBL"], bounds],
        ["확대 필터 통과 REINVENT4", s["filter_pass"]["REINVENT"], "ChEMBL과 동일한 물성·독성 기준"],
        ["활성 예측 전 구조 처리 제외", sum(s["filter_pass"].values())-s["activity_prediction_rows"],
         "fragment·원소·중복·기존 DHODH 구조 정리"],
        ["활성 예측 대상", s["activity_prediction_rows"], "표준화·중복 제거 후 구조"],
        ["두 모델 활성 기준 통과", s["activity_gate"]["retained"],
         "AttentiveFP·ExtraTrees pIC50 ≥ 6, |차이| ≤ 1.5"],
        ["3D 준비 통과 모화합물", s["structure_preparation_parents"], "검증된 3D state ≥ 1"],
        ["무효 상태 제외 후 모화합물", s["pareto_input_parents"], "GNINA 유효 state 보유"],
        ["6목적 Pareto set", s["pareto_sets"]["six_objective_pareto_set"],
         "AttentiveFP·CNNaffinity·logS 최대, AMES·hERG·DILI 최소"],
        ["Tanimoto ≥ 0.40 적용 후", len(s["final_priority_after_similarity_and_agreement"]),
         "학습 최근접 Tanimoto ≥ 0.40"],
    ]
    if focus := facts.get("course_focus"):
        failures = focus["failures"]
        stages = {r[0]:r for r in facts["course"]["flow"]}
        invalid = failures["sanitization"]
        details = {
            "ChEMBL 예측 실패 행": "SMILES 입력 검증 실패" if set(failures["input_failure_messages"]) == {"Empty or invalid SMILES"} else "ADMET 입력 실패",
            "3D 준비 통과 모화합물": f'유효 state ≥ 1 · 준비 제외 {stages["3D_structure_preparation"][5]}개',
            "무효 상태 제외 후 모화합물": (
                f'정제 실패 {invalid["failed_states"]} states · {invalid["failed_poses"]} poses 제외, '
                f'유효 state가 없는 모화합물 {stages["GNINA_parent_aggregation"][5]}개 탈락'),
            "Tanimoto ≥ 0.40 적용 후": " · ".join(s["final_priority_after_similarity_and_agreement"]),
        }
        for row in screen:
            row[2] = details.get(row[0], row[2])
    follow = [["고유 유사체", a["unique_analogues"], a["scaffolds"]]]
    for name, key in [
        ("활성 통과", "activity_pass"), ("ADMET 통과", "ADMET_pass"),
        ("활성·ADMET 공동 통과", "joint_pass"), ("표준 docking", "standard_docking"),
        ("보충 docking", "supplementary_docking"), ("전체 docking 성공", "all_docking_available"),
        ("PoseBusters 통과", "PoseBusters_all_22_pass"), ("6목적 Pareto set", "six_objective_pareto_set"),
        ("Tanimoto ≥ 0.40 적용 후", "exploratory_hits_Tanimoto_ge_0_40"),
    ]:
        follow.append([name, a[key]["molecules"], a[key]["scaffolds"]])
    return [("최초 선별", ["단계", "건수", "기준"], screen),
            ("후속 평가", ["구분", "유사체 수", "scaffold 수"], follow)]


def adme_table(facts):
    """Return a three-row auxiliary prediction comparison from the two source-bound candidates."""
    evidence = facts.get("decision_evidence", {})
    pair = evidence.get("candidate_comparison", {})
    difference = evidence.get("primary_minus_alternative_ADMET", {})
    primary, alternative = pair.get("CHEMBL4931814"), pair.get("CHEMBL5952135")
    if not primary or not alternative or not difference:
        return None
    metrics = [
        ("PAMPA_NCATS", "PAMPA_NCATS"),
        ("CYP3A4 억제", "CYP3A4_inhibition_score"),
        ("CYP2D6 억제", "CYP2D6_inhibition_score"),
    ]
    return {
        "columns": ["보조 예측", "CHEMBL4931814", "CHEMBL5952135", "우선−대안"],
        "rows": [[label, f'{primary[key]:.4f}', f'{alternative[key]:.4f}', f'{difference[key]:+.4f}']
                 for label, key in metrics],
    }


def table_registry(facts):
    """Bind short author-selected identifiers to the same tables used in the audit."""
    tables = {}
    for key, (_, columns, rows) in zip(('initial', 'followup'), evidence_tables(facts), strict=True):
        tables[key] = dict(columns=columns, rows=rows)
    cv = facts['validation_contract']
    tables['oof'] = dict(columns=cv['columns'], rows=cv['rows'])
    comparisons = facts['science_contract']['required_tables']
    by_header = {'ID':'candidates', '활성 목적':'order', '활성 기준':'ablation', '대조군 순위 지표':'controls'}
    for table in comparisons:
        key = by_header[table['columns'][0]]
        if key in tables:
            raise ValueError('Duplicate comparison table ' + key)
        tables[key] = table
    if set(by_header.values()) - tables.keys():
        raise ValueError('Missing comparison table')
    auxiliary = adme_table(facts)
    if auxiliary:
        tables['adme'] = auxiliary
    if facts.get('model_card'):
        tables['model_card'] = facts['model_card']
    return tables


def model_name(key):
    return "ExtraTrees" if "ExtraTrees" in key else key.split("_")[0]


METRICS = ("RMSE", "R²", "Spearman")


def validation_contract(extra):
    # The same compact numbers drive the authoring request and submission check.
    by_protocol = {}
    for row in extra['independent_recalculation']:
        by_protocol.setdefault(row['model'], {})[row['protocol']] = row['pooled_RMSE']
    def f(k):
        return [format(by_protocol[k][p],'.3f') for p in ('scaffold_5fold','assay_component_5fold')]
    return dict(
        columns=['모델','scaffold 검증 RMSE','assay 검증 RMSE'],
        rows=[['AttentiveFP',*f('attentivefp_mean')],['ExtraTrees',*f('extratrees')]],
        n=extra['validation']['development_n'],
        benchmark_ms=[(r['model'],r['device'],r['ms_median']) for r in extra['diagnostics']['benchmark_replay']],
        screening_evidence=[r['screen'] for r in extra['research']['ablation']['gates']],
        control_auroc={k:row['AUROC'] for k,row in extra['diagnostics']['docking_scores'].items()})


def draft_facts(facts, *, reduced=False):
    """Use original names and values. Leave the full records available to local checks and repairs."""
    if not facts.get('decision_evidence') or not facts.get('posthoc'):
        return facts
    out = dict(facts)
    study = facts['posthoc']
    ctx = study['candidate_context']
    selected = {'candidate_context': {
        'new_panel': [x for x in ctx['new_panel'] if x['name'] in
                      ('brequinar','teriflunomide') or x['id'] in facts['decision_evidence']['candidate_comparison']],
        'new_panel_total':len(ctx['new_panel']),
        'original_panel': [x for x in ctx['original_panel'] if x['id'] in facts['decision_evidence']['candidate_comparison']],
        **{k:ctx[k] for k in ('methods','reference_observations','original_ProLIF','contact_scope')},
    }}
    for name, keys in {
        'selectivity': ('scope','method','queries','primary_predictions','interpretation_contract'),
        'aml_public': ('endpoint','group_definition','group_statistics','comparisons','interpretation'),
        'stereo_sensitivity': ('scope','analogue_population','analogues_with_unspecified_stereo',
                              'enumerated_stereoisomers','frozen_model_stereo_test','chirality_aware_ExtraTrees'),
    }.items():
        selected[name] = {k:study[name][k] for k in keys}
    out['posthoc'] = selected
    if reduced:
        out['course'] = {k:facts['course'][k] for k in ('claim_scopes','candidate_trace','targets','model_registry')}
        out['science_contract'] = {k:facts['science_contract'][k] for k in
            ('candidate','applicability','conclusion_invariants','selection_order','population_audit')}
        for name in ('selectivity','aml_public','stereo_sensitivity'):
            selected[name] = {k:v for k,v in selected[name].items() if k in
                              ('scope','primary_predictions','endpoint','comparisons','frozen_model_stereo_test')}
    if "model_card" in out:
        # model_card and decision_evidence.model_roles already cover the seven entries.
        out["course"] = {k:v for k,v in out["course"].items() if k != "model_registry"}
    return out


def instructions(facts, citations, *, reduced=False):
    return (
        '\n검산 자료. 조건별 집계와 단위를 보존한다. 등록 표의 열과 수치는 조판기가 연결한다. '
        '참조용 자료마다 별도 표를 만들 의무는 없다.\n'
        + json.dumps(evidence_tables(facts), ensure_ascii=False) +
        '\n' + json.dumps(draft_facts(facts, reduced=reduced), ensure_ascii=False, allow_nan=False) +
        '\n인용할 때만 [번호]를 붙인다. 참고문헌은 인용한 자료마다 한 문단에 [번호] 자료명 URL 형식으로 '
        '1부터 연속해서 쓴다. 아래의 자료명과 URL을 대응시킨다.\n'
        + json.dumps(citations,ensure_ascii=False))


def _number(value):
    text = str(value).strip()
    if not re.fullmatch(r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?", text):
        return None
    return Decimal(text.replace(",", ""))


def _key(x):
    return re.sub(r"\s+", "", str(x)).casefold()


def _column_index(columns, *patterns):
    for i, column in enumerate(columns):
        if any(re.search(pattern, str(column), re.I) for pattern in patterns):
            return i
    return None


def _matching_rows(table, expected_label):
    """Match a required stage independent of row order and explanatory suffixes."""
    wanted = _key(expected_label)
    matches=[row for row in table.get("rows", [])
             if row and (_key(row[0]) == wanted or _key(row[0]).startswith(wanted + "("))]
    if not matches and wanted==_key("활성 예측 대상"):
        # In a full flow table the immediately preceding step exposes this count.
        cols=table.get("columns",[])
        if all(_column_index(cols,p) is not None for p in ("입력","유지|통과","제외")):
            return _matching_rows(table,"활성 예측 전 구조 처리 제외")
    return matches


def check_tables(tables, facts, errors, locations=None):
    def at(table,row,column):
        base=(locations or {}).get(id(table))
        if base is None or column is None:
            return ""
        index=next(i for i,r in enumerate(table["rows"]) if r is row)
        return f"{base}.rows[{index}][{column}] — "
    for topic, header, rows in evidence_tables(facts):
        n = len(header)
        # Solar may preserve the required facts while adding unit/input/retained/
        # excluded/evidence columns. Identify the table by its stage column and
        # required stage labels instead of requiring a two-column prefix.
        matches = []
        for table in tables:
            columns = table.get("columns", [])
            if not columns or _key(columns[0]) != _key(header[0]):
                continue
            if all(len(_matching_rows(table, expected[0])) == 1 for expected in rows):
                matches.append(table)
        if len(matches) != 1:
            errors.append(f"{topic} 집계표 누락 또는 중복. 필수 열 {header}")
            continue
        table = matches[0]
        columns = table["columns"]
        count_index = _column_index(columns, r"^건수$", r"유사체\s*수", r"molecules?")
        scaffold_index = _column_index(columns, r"scaffold\s*수", r"골격\s*수")
        input_index = _column_index(columns, r"입력", r"input")
        retained_index = _column_index(columns, r"유지", r"통과", r"결과", r"retained")
        excluded_index = _column_index(columns, r"제외", r"탈락", r"excluded")
        for expected in rows:
            got = _matching_rows(table, expected[0])[0]
            if topic == "최초 선별" and count_index is None:
                label = str(expected[0])
                if re.search(r"실패|(?:처리\s*)?제외$", label):
                    stage_count_index = excluded_index
                elif re.search(r"통계|입력|요청", label):
                    stage_count_index = input_index
                else:
                    stage_count_index = retained_index
            else:
                stage_count_index = count_index
            indices = [stage_count_index] if topic == "최초 선별" else [count_index, scaffold_index]
            audited_values = expected[1:2] if topic == "최초 선별" else expected[1:]
            for value, index in zip(audited_values, indices):
                if index is not None and index < len(got):
                    actual = _number(got[index])
                    if (topic == "최초 선별" and count_index is None and actual is None and input_index is not None
                            and all(j is not None and _key(got[j]) in ("—","–","-","")
                                    for j in (retained_index,excluded_index))
                            and re.search("ChEMBL|REINVENT4|확대 입력",str(expected[0]))):
                        actual=_number(got[input_index])
                else:
                    # An expanded audit table may distribute its one required
                    # stage total over input/retained rather than a count column.
                    actual = None
                if actual != value:
                    errors.append(at(table,got,index)+f"{topic} 표 행 불일치 — 단계 값 기준 {expected}")
                    break
            if all(index is not None and index < len(got)
                   for index in (input_index, retained_index, excluded_index)):
                supplied, retained, excluded = map(
                    lambda index: _number(got[index]),
                    (input_index, retained_index, excluded_index))
                if None not in (supplied, retained, excluded) and supplied - retained != excluded:
                    errors.append(f"{topic} 제외 수 산술 불일치 — {expected[0]}")
    if 'validation_contract' in facts:
        v=facts['validation_contract']
        matches=[t for t in tables if list(map(_key,t['columns'][:3]))==list(map(_key,v['columns']))]
        if len(matches)!=1 or len(matches[0]['rows'])!=2:
            errors.append('검증 RMSE 표 필수 열과 두 행 확인 ' + str(v['columns']))
        else:
            for expected in v['rows']:
                rows=[row for row in matches[0]['rows'] if _key(row[0])==_key(expected[0])]
                if len(rows)!=1:
                    errors.append('OOF 검증 RMSE 모델 누락 또는 중복 '+expected[0])
                    continue
                for j in (1,2):
                    if _number(rows[0][j])!=_number(expected[j]):
                        errors.append(at(matches[0],rows[0],j)+'OOF 검증 RMSE 불일치 '+str(expected))
    metrics = {model_name(name): [f"{row[k]:.3f}" for k in ("RMSE", "R2", "Spearman")]
               for name, row in facts["model_evaluation"]["models"].items()}
    for t in tables:
        for j, head in enumerate(t["columns"]):
            if re.search(r"검증|validation|학습|train|OOF|fold|assay|CV", head, re.I):
                continue
            for k, metric in enumerate(METRICS):
                if metric.lower() not in head.replace("R2", "R²").lower():
                    continue
                for row in t["rows"]:
                    names = [m for m in metrics if m.lower() in str(row[0]).lower()]
                    if len(names) == 1:
                        model = names[0]
                        if _number(row[j]) != Decimal(metrics[model][k]):
                            errors.append(at(t,row,j)+f"{model} 시험 {metric} 불일치. 기준 {metrics[model][k]}")


def check_references(body, refs, urls, errors, warnings=None):
    warnings = warnings if warnings is not None else []
    order = [int(num) for group in re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", body)
             for num in group.split(",")]
    cited = set(order)
    if list(dict.fromkeys(order)) != sorted(cited):
        warnings.append("본문 인용 첫 등장 순서 확인")
    valid = set(range(1, len(refs)+1))
    invalid = sorted(cited - valid)
    if invalid:
        errors.append("본문 인용 번호가 참고문헌 범위를 벗어남: " + ", ".join(map(str, invalid)))
    if not cited:
        errors.append("본문 source 인용 누락")
    unused = sorted(valid - cited)
    if unused:
        warnings.append("본문에서 사용하지 않은 참고문헌: " + ", ".join(map(str, unused)))
    seen = set()
    for i, ref in enumerate(refs, 1):
        match = re.fullmatch(r"\[(\d+)\]\s+(.+?)\s+(https?://\S+)", ref.strip())
        if not match or int(match[1]) != i or len(re.findall(r"https?://", ref)) != 1:
            errors.append(f"참고문헌 {i} 번호 또는 자료명·URL 형식 오류")
        elif match[3] not in urls or match[3] in seen:
            errors.append(f"참고문헌 {i} 미등록 또는 중복 URL")
        else:
            seen.add(match[3])
    if re.search(r"\[\d+\s*[-–]\s*\d+\]", body):
        errors.append("인용 번호는 범위 대신 명시적인 번호 목록 사용")
    if re.search(r"https?://", body):
        errors.append("본문 내 URL 노출")


# These are narrow contradictions. Ambiguous claims are sent to review instead.
CONTRADICTIONS = {
    "가상 활성값 예시 또는 잘못된 통과 판정":
        r"(?:예를\s*들어|가령|가정하|가상의?|예시).{0,100}(?:AttentiveFP|ExtraTrees|pIC50)\s*[\d=]|"
        r"6\.2.{0,35}5\.8.{0,60}(?:두 모델 모두 6 이상|통과한다|충족한다)",
    "근거 없는 산소 함유 융합 고리명":
        r"퓨로\s*\[|푸로\s*\[|furo\s*\[|furopyrimidine|퓨로피리미딘|퓨란\s*고리",
    "6목적 집합과 유사도 적용 후 후보 수 혼동":
        r"(?:6|여섯)\s*목적.{0,18}(?:전선|집합|Pareto\s*(?:set|front))(?:에서|은|는|이|가|의 크기는)?\s*(?:단\s*)?(?:유일|하나|1\s*개(?!\d))",
    "REINVENT4 생성 요청과 유효 입력 혼동":
        r"REINVENT4?\s*(?:생성\s*(?:구조|물)\s*)?2000\s*(?:행|개)에\s*대해\s*(?:추론|예측|ADMET)|"
        r"확대\s*(?:실행|선별|분석).{0,25}REINVENT4?.{0,10}318\s*개|초기\s*(?:실행|선별|분석).{0,20}REINVENT4?.{0,10}322\s*개",
    "표준·보충 docking 집계 혼동":
        r"표준\s*(?:도킹|docking)[^;\n]{0,12}261\s*개|표준\s*(?:도킹|docking).{0,18}259\s*개.{0,70}(?:별도|보충).{0,14}2\s*개\s*포함|"
        r"표준\s*(?:도킹|docking)\s*259\s*개[·, /에]+(?:해당하는\s*)?(?:(?:scaffold|골격)\s*104\s*종|104\s*(?:종|개)\s*(?:scaffold|골격))",
    "ExtraTrees 시험 RMSE는 낮고 R²는 높음":
        r"ExtraTrees.{0,28}RMSE.{0,25}R[²2].{0,24}AttentiveFP.{0,55}보다\s*낮|"
        r"ExtraTrees.{0,18}AttentiveFP보다\s*(?:시험\s*)?(?:R[²2](?:가|는)?\s*(?:더\s*)?낮|RMSE(?:가|는)?\s*(?:더\s*)?높)|"
        r"ExtraTrees.{0,25}RMSE.{0,8}R[²2].{0,8}모두\s*낮",
    "내부 파일 또는 작성 지시문 노출":
        r"(?:^|\s|[('‘])(?:experiment|skill|report|analogue_evaluation)[/\\]|"
        r"\.(?:csv|json|py|yaml|docx|png|md)\b|(?:\.json|\.csv|\.py)(?:을|를|에서|의)|"
        r"작성\s*지침|검수\s*메모|스킬을|프롬프트|(?:표|그림|본문)에\s*.{0,24}(?:배치한다|작성한다|기재한다)",
    "ChEMBL 통계와 처리 입력을 탈락 수로 해석":
        r"23329\s*(?:개|행|건).{0,15}(?:탈락|제거|제외)(?:했|됐|되었|했다|하였다|시켰|시킨)",
    "PAINS 적용 단계 혼동":
        r"확대\s*(?:실행|선별|분석).{0,15}PAINS.{0,20}(?:제외했|제거했|배제했|적용했)",
    "후속 평가 범위 혼동":
        r"유사체.{0,40}(?:평가|계산)(?:가|이)?\s*(?:미완료|수행되지|완료되지|예정)|생성 직후의 구조 탐색 결과일 뿐",
}


STYLE_ADVISORIES = {
    "한계형 관용구 반복 대신 평가 범위를 직접 기술":
        r"지만[^.!?\n]{0,65}(?:가|이)\s*아니다|일\s*뿐이다|(?:의미|입증|검증)하지\s*않는다|"
        r"(?:우열|결론|효능).{0,20}단정하지\s*않는다",
    "전문용어는 원어 사용 권장":
        r"스[캐케]폴드|홀드\s*아웃|파레토|타니모토|핑거프린트|도킹",
    "편집형 또는 방어적 서술을 직접적인 연구 범위로 수정 권장":
        r"활동 예측|쓰지 않는다|기재해야|서술하지 않|작성하지 않|확인하도록 한다|"
        r"뜻하지 않|입증하지는 않|(?:일|할|될|을|는) 뿐(?:이다| )|검증하지 않|의미하지 않",
}


def flow(section):
    """Use the actual Word reading order for verification and references."""
    paragraphs = section['paragraphs']
    count = len(paragraphs)
    grouped = {}
    for key in ('tables','figures'):
        last = 0
        for j,item in enumerate(section.get(key, []),1):
            pos = item.get('after_paragraph',count)
            if type(pos) is not int or not max(last,min(1,count)) <= pos <= count:
                raise ValueError(f'{key}[{j-1}] after_paragraph must be in order, 1..{count}')
            grouped.setdefault(pos,[]).append((key,j,item))
            last = pos
    for i in range(count+1):
        if i:
            yield 'paragraphs', i, paragraphs[i-1]
        yield from grouped.get(i,[])


def content_blocks(data):
    yield "제목", data["title"]
    yield "개요", data["overview"]
    for i, section in enumerate(data["sections"][:-1], 1):
        yield f"절 {i}", section["heading"]
        for key,j,item in flow(section):
            if key=='paragraphs':
                yield f"절 {i} 문단 {j}", item
                continue
            kind = '그림' if key=='figures' else '표'
            loc = f"절 {i} {kind} {j}"
            if kind=='표':
                for row in [item["columns"], *item["rows"]]:
                    yield loc, " | ".join(map(str, row))
            yield loc, item["caption"]
            if kind=='그림':
                yield loc + " 해석", item["interpretation"]


def check_text(blocks, errors, warnings):
    for where, text in blocks:
        normalized = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", normalized):
            for reason, pattern in CONTRADICTIONS.items():
                if re.search(pattern, sentence, re.I):
                    errors.append(f"{where} — {reason}")
            for reason, pattern in STYLE_ADVISORIES.items():
                if re.search(pattern, sentence, re.I):
                    warnings.append(f"{where} — {reason}")
            if re.search(r"이 분할은.{0,12}scaffold와 assay 연결 성분을 분리",sentence,re.I):
                errors.append(f"{where} — held-out scaffold와 별도 assay-component OOF 구분")
            if re.search(r"CHEMBL4931814\s*이하\s*유사도.{0,18}<\s*0\.40\b",sentence):
                errors.append(f"{where} — 후보 유사도 0.4054 이하와 Tanimoto 0.40 미만 구분")
            if re.search(r"(?:단일 표본|singleton)\s*scaffold.{0,40}다양성.{0,25}제한되었음을 의미",sentence,re.I):
                errors.append(f"{where} — singleton 수만으로 다양성 제한 단정 금지. 골격별 표본 집중도와 구분")
            if re.search(r"2899766개\s*구조",sentence):
                warnings.append(f"{where} — 입력 레코드 합계와 고유 구조 수 구분")
            if "CHEMBL4931814" in sentence and re.search(r"(?:0\.40|유사도|Tanimoto)", sentence, re.I) is None:
                if re.search(r"(?:Pareto|비지배).{0,18}유일", sentence, re.I):
                    warnings.append(f"{where} — 433개와 1개를 구분하는 조건 확인")
    starts = [t.strip() for loc, t in blocks if loc.endswith("해석")]
    if sum(t.startswith("이 그림은") for t in starts) > 1:
        warnings.append("반복되는 그림 해석 도입부를 관찰 결과로 바꿀 것")
    if sum(bool(re.search(r"입증|검증되지|일 뿐|아니다|할 수 없", t)) for _, t in blocks) > 1:
        warnings.append("한계 서술의 중복 여부 확인")


SPECIALIZED_ACRONYMS = {
    "EF": (r"enrichment\s+factor", r"농축\s*(?:계수|배수)"),
    "OOF": (r"out[- ]of[- ]fold", r"fold\s*외부"),
    "RSS": (r"resident\s+set\s+size", r"상주\s*메모리"),
    "AUROC": (r"area\s+under\s+(?:the\s+)?receiver", r"수신자\s*조작\s*특성.*곡선\s*아래\s*면적"),
}


def check_style_advisories(blocks, warnings):
    """Flag a small set of editorial issues without blocking reproduction."""
    seen_sentences = {}
    for where, text in blocks:
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", text.strip()):
            normalized = re.sub(r"\s+", " ", sentence).strip()
            if len(normalized) < 100:
                continue
            if normalized in seen_sentences:
                warnings.append(
                    f"{where} — 긴 문장 반복 확인 (첫 등장: {seen_sentences[normalized]})")
            else:
                seen_sentences[normalized] = where

    for acronym, expansions in SPECIALIZED_ACRONYMS.items():
        for where, text in blocks:
            match = re.search(rf"(?<![A-Za-z]){re.escape(acronym)}(?![A-Za-z])", text)
            if not match:
                continue
            context = text[max(0, match.start()-100):match.end()+100]
            if not any(re.search(pattern, context, re.I) for pattern in expansions):
                warnings.append(f"{where} — {acronym} 첫 사용 시 원어 또는 의미 병기 확인")
            break


def _reported_number(sentence, label):
    match = re.search(
        rf"{label}(?:\s*(?:값|factor))?(?:은|는|이|가)?\s*[:=]?\s*(-?\d+(?:\.\d+)?)",
        sentence, re.I)
    return Decimal(match.group(1)) if match else None


def _matches_ef(value, expected):
    # Accept a rounded display, while keeping the registered three-decimal checks.
    if value == expected:
        return True
    places = -value.as_tuple().exponent
    return 1 <= places < 3 and value == expected.quantize(Decimal(1).scaleb(-places))


def check_course_claims(blocks, facts, errors, warnings):
    """Check only directly scoped claims supported by frozen course evidence."""
    course = facts.get("course")
    if not course:
        return

    enrichment = course.get("holdout_enrichment", {})
    expected_ef = {}
    for model, rows in enrichment.get("models", {}).items():
        for row in rows:
            if len(row) >= 4:
                expected_ef[(model.casefold(), int(row[0]))] = Decimal(str(row[3]))

    for where, text in blocks:
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
            models = [name for name in enrichment.get("models", {})
                      if re.search(rf"(?<![A-Za-z]){re.escape(name)}(?![A-Za-z])", sentence, re.I)]
            percents = [int(x) for x in re.findall(r"(?:Top|상위)\s*[-]?\s*(1|5|10)\s*%", sentence, re.I)]
            ef = _reported_number(sentence, r"(?<![A-Za-z])EF(?![A-Za-z])")
            # Solar reviews compound statements. Do not bind the first number to every clause.
            if len(re.findall(r"(?<![A-Za-z])EF(?![A-Za-z])", sentence, re.I)) > 1:
                ef = None
            if len(models) == len(set(percents)) == 1 and ef is not None:
                expected = expected_ef.get((models[0].casefold(), percents[0]))
                if expected is not None and not _matches_ef(ef, expected):
                    errors.append(
                        f"{where} — {models[0]} Top {percents[0]}% EF 불일치. 기준 {expected}")

            if not models and re.search(r"(?:random|무작위).{0,25}(?:baseline|기준)", sentence, re.I):
                value = ef
                baseline = enrichment.get("baseline")
                if value is not None and baseline is not None and value != Decimal(str(baseline)):
                    errors.append(f"{where} — 무작위 기준 EF 불일치. 기준 {baseline}")
            if not models and re.search(r"(?:ceiling|상한)", sentence, re.I):
                value = ef
                ceiling = enrichment.get("ceiling_fixed_sample")
                if value is not None and ceiling is not None and not _matches_ef(value, Decimal(str(ceiling))):
                    errors.append(f"{where} — 고정 시험집합 EF 상한 불일치. 기준 {ceiling}")

            cnn = course.get("CNNscore", {})
            if not cnn or not re.search(r"CNNscore", sentence, re.I):
                continue
            # A sentence may state both population counts in comma-separated
            # clauses.  Evaluate each explicit claim separately so a later,
            # negated reference to Pareto membership cannot relabel an earlier
            # five-item comparison list as the full Pareto count.
            for clause in re.split(r"(?<!\d),(?!\d)|;|\b(?:whereas|while)\b", sentence):
                higher_after = re.search(
                    r"(?:높|상회|초과)[^.!?\d]{0,28}?(\d{1,4})\s*개", clause, re.I)
                higher_before = re.search(
                    r"(\d{1,4})\s*개(?:의\s*)?(?:구조|화합물|분자).{0,18}(?:CNNscore.{0,12})?(?:가|이)?\s*(?:더\s*)?(?:높|상회|초과)",
                    clause, re.I)
                scoped_count = re.search(r"(?:중|of)\s*(\d{1,4})\s*개", clause, re.I)
                higher = higher_after or higher_before or scoped_count
                if higher is None:
                    continue
                count = int(higher.group(1))
                all_scope = bool(re.search(
                    r"(?:전체|all\s+valid|GNINA[- ]?retained|2,?507)", clause, re.I))
                front_scope = bool(re.search(r"(?:Pareto|front|433)", clause, re.I))
                if all_scope ^ front_scope:
                    expected = cnn["higher_all"] if all_scope else cnn["higher_front"]
                    if count != expected:
                        scope = "전체 GNINA-retained" if all_scope else "six-objective Pareto set"
                        errors.append(
                            f"{where} — {scope} CNNscore 상위 개수 불일치. 기준 {expected}")
                elif not all_scope and not front_scope:
                    if not re.search(
                        r"(?:비교|예시|목록)\s*(?:물질|화합물|구조)|"
                        r"(?:comparison|example|listed)\s+(?:compound|molecule|structure)",
                        clause,
                        re.I,
                    ):
                        warnings.append(
                            f"{where} — CNNscore 상위 {count}개의 비교 집합"
                            f"(전체 {cnn['all_valid']}개 또는 Pareto {cnn['front']}개) 명시")



def check_quantities(blocks, facts, errors):
    """Match explicitly labelled results, not thresholds, raw IDs or comparison compounds."""
    predictions = facts["final_candidate"]["predictions"]
    models = facts["model_evaluation"]["models"]
    pairs = {}
    for table in facts.get("science_contract",{}).get("required_tables",[]):
        if table["columns"][:3] == ["ID","AttentiveFP pIC50","ExtraTrees pIC50"]:
            pairs.update({row[0]:row[1:3] for row in table["rows"]})
    for where, text in blocks:
        for row in facts.get("science_contract",{}).get("ablation",[]):
            normalized = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)
            if re.search(rf"(?<!\d){row['screen']}개\s*중\s*{row['test_selected']}개",normalized):
                errors.append(f"{where} — ablation의 library 유지 수와 시험집합 253개 중 선택 수 구분")
        subject = None
        for sent in re.split(r"(?<=[.!?])\s+|\n+", text):
            oof_scope = re.search(
                r"\bOOF\b|out[- ]of[- ]fold|(?:scaffold|assay(?:[- ]component)?)\s*"
                r"(?:5[- ]?fold|CV|교차\s*검증|검증)|검증\s*(?:집합|세트|RMSE)|validation|"
                r"학습\s*(?:RMSE|오차)", sent, re.I)
            holdout_scope = re.search(
                r"held[- ]?out|holdout|시험\s*(?:집합|세트|RMSE|성능)|test\s*(?:set|RMSE|performance)",
                sent, re.I)
            # Check only a named model, protocol and RMSE linked in the same clause.
            for m in re.finditer(r"(AttentiveFP|ExtraTrees)(?:의|는|은)?\s*(scaffold|assay)"
                                 r"(?:[- ]component| 연결 성분)?\s*(?:5[- ]?fold|검증|CV)?\s*"
                                 r"(?:pooled\s*)?(?:OOF\s*)?RMSE[는은이가]?\s*[:=]?\s*(\d+\.\d+)",sent,re.I):
                for row in facts.get("validation_contract",{}).get("rows",[]):
                    idx = 1 if m[2].lower()=="scaffold" else 2
                    if _key(m[1])==_key(row[0]) and not rounded_equal(m[3],float(row[idx])):
                        errors.append(f"{where} — {row[0]} {m[2]} OOF RMSE 기준 {row[idx]}")
            # Restrict to unambiguous model+metric pairs.
            for name, values in models.items():
                model = model_name(name)
                if oof_scope and not holdout_scope:
                    continue
                for field, metric in zip(("RMSE", "R2", "Spearman"), METRICS):
                    label = r"R[²2]" if field == "R2" else metric
                    m = re.search(rf"{model}(?:\s*\+\s*Ridge| D-MPNN)?(?:의|는|은)?\s*(?:시험\s*)?"
                                  rf"{label}(?:가|는|은|이)?\s*[:=]?\s*(-?\d+\.\d+)", sent, re.I)
                    if m and not rounded_equal(m[1], values[field]):
                        errors.append(f"{where} — {model} {metric} 값 확인")
            ids = set(re.findall(r"CHEMBL\d+|M2M_\d+", sent))
            # An ID in parentheses after a score names the comparator, not the subject.
            head = re.search(r"(CHEMBL\d+|M2M_\d+)(?:는|은|의|가|이|\s)",sent)
            if head and not re.search(r"(?:AttentiveFP|ExtraTrees)\s*pIC50",sent[:head.start()],re.I):
                subject = head[1]
            cmp = re.search(r"(AttentiveFP|ExtraTrees)\s*pIC50[은는이가]?\s*([0-9]+\.[0-9]+)"
                            r"[^.!?]{0,32}?(CHEMBL\d+)\s*[(]\s*([0-9]+\.[0-9]+)\s*[)]",sent,re.I)
            if cmp and cmp[3] in pairs:
                pos = int(cmp[1].lower() == 'extratrees')
                for ident, number in [(subject,cmp[2]),(cmp[3],cmp[4])]:
                    if ident in pairs and not rounded_equal(number,pairs[ident][pos]):
                        errors.append(f"{where} — {ident} {cmp[1]}_pIC50 값 확인")
                if ids == {cmp[3]}:
                    continue
            if re.search(r"표적별|교차\s*표적|선택성|입체\s*민감도|chiral|MEN1|WEE1|KDM1A|ENPP1|재학습|별도\s*모델",sent,re.I):
                continue
            if ids != {facts["final_candidate"]["id"]} or re.search(r"비교\s*물질|유사체|기준값", sent):
                continue
            for label, expected in predictions.items():
                key = re.escape(label).replace("_pIC50", r"(?:\s*예측)?\s*pIC50")
                if label == "nearest_train_Tanimoto":
                    key = r"Tanimoto(?:\s*similarity|\s*유사도)?"
                # A filter threshold is not a candidate value. Continue looking
                # for the measured/estimated value in the same sentence.
                suffix = r"|\s*(?:기준|임계|경계|컷오프|cutoff|threshold)" if label == "nearest_train_Tanimoto" else ""
                m = re.search(rf"{key}(?:는|은|가|이)?\s*[:=]?\s*([−-]?\d+\.\d+)(?!\d|\s*(?:이상|미만|이하|초과){suffix})",
                              sent, re.I)
                if (m and label == "nearest_train_Tanimoto"
                        and re.search(r"(?:부모|모체|parent)(?:\s*(?:구조|분자|대비|와의|중앙값?|median|compound))*\s*$",
                                      sent[:m.start()], re.I)):
                    # Parent-to-analogue similarity has a different reference
                    # and population from the nearest training neighbour.
                    continue
                if m and not rounded_equal(m[1], expected):
                    if facts.get("posthoc") and label not in ("nearest_train_Tanimoto","ChemBERTa_pIC50"):
                        continue
                    # Same molecule, different preparation and different similarity reference.
                    if re.search(r"사후|동일\s*조건|단일\s*입력|11개|패널|재도킹|matched",text,re.I):
                        matched = facts.get("posthoc",{}).get("candidate_context",{}).get("new_panel",[])
                        field = {"logS":"Solubility_AqSolDB","nearest_train_Tanimoto":"tanimoto_to_lead"}.get(label,label)
                        if any(row["id"]==head_id and field in row and rounded_equal(m[1],row[field])
                               for head_id in ids for row in matched):
                            continue
                    errors.append(f"{where} — CHEMBL4931814 {label} 값 확인")


def rounded_equal(text, value):
    number = Decimal(text.replace("−", "-"))
    return abs(Decimal(str(value)) - number) <= Decimal(5).scaleb(number.as_tuple().exponent - 1)


METHODS = {
    "GNINA": "https://doi.org/10.1186/s13321-021-00522-2",
    "REINVENT4": "https://doi.org/10.1186/s13321-024-00812-5",
    "AttentiveFP": "https://pubmed.ncbi.nlm.nih.gov/31408336/",
    "ADMET-AI": "https://pubmed.ncbi.nlm.nih.gov/38913862/",
}


_COUNT_MODELS = {
    "AttentiveFP": r"AttentiveFP",
    "ExtraTrees": r"ExtraTrees",
    "mean": r"(?:산술\s*)?평균|mean",
    "minimum": r"최솟값|최소값|minimum",
}
_SIM_FIRST = (r"유사도.{0,30}?(?:먼저|우선(?!\s*(?:후보|순위|물질))|선적용)|(?:먼저|선적용).{0,20}유사도|"
              r"similarity.{0,25}(?:first|before|preced)|first.{0,20}similarity")
_COUNT_TOKEN = re.compile(r"(?<![\d.])(\d+)\s*(?:개|건|종|후보|compounds?|molecules?|candidates?)", re.I)


def _attributed_counts(sentence, models):
    """Keep intermediate denominators and adjacent model labels out of final counts."""
    sentence = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", sentence)
    label = re.compile("|".join(f"(?P<{m}>{_COUNT_MODELS[m]})" for m in models), re.I)
    labels = list(label.finditer(sentence))
    counts = [c for c in _COUNT_TOKEN.finditer(sentence)
              if not re.match(r"\s*(?:중|에서|→|중에서|out of)", sentence[c.end():], re.I)]
    if not labels or not counts:
        return []
    if len(labels) > 1 and labels[-1].end() <= counts[0].start():
        if len(counts) == len(labels) and re.search(r"각각|순으로|respectively",sentence,re.I):
            return [(m.lastgroup, int(c[1])) for m,c in zip(labels,counts)]
        if len(counts)==1 and re.search(r"씩|모두|각각|each|both",sentence,re.I):
            return [(m.lastgroup,int(counts[0][1])) for m in labels]
        return []  # ambiguous group: exact per-model tables are independently checked
    pairs = []
    reverse = counts[0].start() < labels[0].start() and not any(
        c.start()>labels[-1].end() for c in counts)
    for i, model in enumerate(labels):
        left = labels[i-1].end() if i else 0
        right = labels[i+1].start() if i+1<len(labels) else len(sentence)
        before = [c for c in counts if left<=c.start()<model.start()]
        after = [c for c in counts if model.end()<=c.start()<right]
        if reverse and before:
            pairs.append((model.lastgroup,int(before[-1][1])))
        elif not reverse and after:
            pairs.append((model.lastgroup,int(after[0][1])))
    return pairs


def _reject_misattributed_counts(text, errors, order_counts=None, ablation_counts=None,
                                 scope_counts=None, test_counts=None):
    """Reject explicit contradictions; the required tables establish completeness."""
    order_counts = order_counts or {"AttentiveFP": 15, "ExtraTrees": 16,
                                    "mean": 16, "minimum": 15}
    ablation_counts = ablation_counts or {"AttentiveFP": 9693, "ExtraTrees": 15901}
    scopes = scope_counts or {("initial", "similarity_then_pareto"):order_counts}
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    for index, sentence in enumerate(sentences):
        if not _COUNT_TOKEN.search(sentence):
            continue
        context = sentence
        if index+1 < len(sentences) and not _COUNT_TOKEN.search(sentences[index+1]) and not re.search(
                r"순서|우선|먼저|선적용|first", sentence, re.I):
            context += " " + sentences[index+1]
        first_sim = bool(re.search(_SIM_FIRST, context, re.I))
        first_pareto = bool(re.search(
            r"Pareto(?:를|를\s*적용| 집합을| set을)?[\s-]*(?:우선|먼저|선적용|first|후\s*유사도|→\s*유사도)",
            context, re.I))
        follow = bool(re.search(r"후속|유사체|follow.up|analogu?es?", context, re.I))
        mixed = follow and re.search(r"최초|initial",context,re.I)
        if (first_sim != first_pareto and not mixed and not re.search(
                r"대조군|control group|ablation|단독\s*선별", sentence,re.I)):
            key = ("followup" if follow else "initial",
                   "similarity_then_pareto" if first_sim else "pareto_then_similarity")
            expected_counts = scopes.get(key)
            if expected_counts:
                stage = "후속" if follow else "최초"
                method = "유사도 우선" if first_sim else "Pareto 우선"
                for model, value in _attributed_counts(sentence, expected_counts):
                    expected = expected_counts[model]
                    if value != expected:
                        errors.append(f"선별 순서 민감도 — {stage} {method} {model}는 {expected}개 (기재 {value}개)")
        if re.search(r"단독\s*선별|ablation|single.model screen", sentence, re.I):
            testing = re.search(r"시험|테스트|holdout|test set", sentence,re.I)
            if testing and re.search(r"라이브러리|library|전체\s*선별",sentence,re.I):
                continue
            expected_counts = test_counts if testing else ablation_counts
            if expected_counts and not re.search(r"진양성|\bTP\b|true positive",sentence,re.I):
                for model, value in _attributed_counts(sentence, expected_counts):
                    expected = expected_counts[model]
                    if value != expected:
                        errors.append(f"추가 검증 수치 연결 오류 — 단독 선별 {model} {expected:,}개 (기재 {value:,}개)")


def check_research(blocks, sections, citations, errors, warnings=None, facts=None):
    refs = sections[-1]["paragraphs"]
    body = "\n".join(t for _, t in blocks)
    for method, url in METHODS.items():
        if url not in citations.values():
            continue
        nums = {str(i) for i,ref in enumerate(refs,1) if ref.strip().endswith(url)}
        found = any(method.lower() in part.lower() and any(
            nums.intersection(re.findall(r"\d+", cite)) for cite in re.findall(r"\[\d+(?:,\s*\d+)*\]",part))
            for _,part in blocks)
        if not found:
            errors.append(method + " 원 논문을 방법 설명과 같은 문단에서 인용")
    if "DataSAIL" in citations:
        phase="https://pmc.ncbi.nlm.nih.gov/articles/PMC12379018/"
        numbers={str(i) for i,ref in enumerate(refs,1) if ref.strip().endswith(phase)}
        if not any("JNJ-74856665" in text and any(numbers.intersection(re.findall(r"\d+",c)) for c in re.findall(r"\[\d+(?:,\s*\d+)*\]",text)) for _,text in blocks):
            errors.append("JNJ-74856665 1상 근거와 해당 문단 인용 확인")
        # Completeness and all four model/count pairs are checked cell-by-cell
        # against science_contract.required_tables. Here, reject contradictory
        # narrative claims without forcing one Korean word order.
        check_reported_counts(blocks, facts, errors)
        for label, pattern in [
            ("후보 비교",r"CHEMBL5952135"),
            ("경험적 오차 범위",r"90\s*%"), ("오차 범위 하한",r"하한|아래쪽 경계|lower bound"),
            ("GPU 실측",r"CUDA|GPU|4060"),
            ("assay 검증",r"assay"), ("적용 범위",r"applicability domain|적용\s*범위"),
            ("계산자원 실측",r"MiB|GiB|MB|ms\b|초당|처리량"),
            ("scaffold 교차검증",r"5[- ]?fold|5겹|5분할"), ("대조군",r"대조군|대조\s*패널"),
            ("반복 생성",r"IntDiv|내부\s*다양성"), ("redocking",r"redocking")]:
            if not re.search(pattern, body, re.I):
                errors.append("추가 검증 결과 누락 — " + label)
        if not re.search(r"RSS|상주 메모리",body,re.I):
            if "메모리" in body and any(f.get("path","").endswith("resource_profile.png") for s in sections for f in s.get("figures",[])):
                if warnings is not None:
                    warnings.append("자원 비교 그림 해석에 CPU RSS와 GPU 메모리 구분 권장")
            else:
                errors.append("추가 검증 결과 누락 — 주 메모리")
        if not any("AttentiveFP" in t and "Pareto" in t and re.search("최대화|목적",t) for _,t in blocks):
            errors.append("Pareto 활성 목적에 AttentiveFP 명시")
        paths = [f["path"] for s in sections for f in s.get("figures",[]) if "path" in f]
        for stem in ["domain_validation","resource_profile"]:
            if sum(path.endswith(stem+".png") for path in paths)!=1:
                errors.append("핵심 검증 그림 필요 — "+stem)
    bad = {
        "활성 통과 수와 GNINA 입력 혼동":r"2,?596\s*개?\s*(?:구조|모화합물|분자|화합물)(?:에|을|를| 모두에).{0,15}GNINA\s*docking",
        "pIC50의 농도 단위 오류":r"IC50\s*\(nM\)의\s*음의\s*로그",
        "최초 Pareto 우선은 1개이고 유사도 우선은 15 또는 16개":r"Pareto를?\s*먼저[^.。]{0,30}유사도(?:(?!1개|반대|역순|먼저|우선|[.。]).){0,44}(?:15|16)개",
        "후속 유사도 우선 ExtraTrees는 7개":r"유사도를?\s*먼저[^.。]{0,20}모든\s*목적에서\s*8개",
        "3D 준비 단계 오류":r"(?:3D|3차원)\s*(?:구조\s*)?준비(?:가|를)?\s*(?:완료된|통과한|통과|완료|성공한)?\s*2,?507",
        "후보 hERG 반올림":r"hERG(?:는|가|값은)?\s*[:=]?\s*0\.279(?!\d)",
        "Pareto 정의":r"다른 모든 구조보다",
        "축 해석":r"대각선 아래.{0,20}일치 정도",
        "유사도 부등호":r"(?:Tanimoto|유사도)\s*(?:similarity)?\s*(?:>\s*0\.40?\b|0\.40?\s*초과)",
        "구조와 scaffold 혼동":r"(?:후속|최종|유사체).{0,25}(?:7개|7종)(?:의)?\s*(?:서로 다른\s*)?scaffold",
        "구조 입력 오류":r"(?:6J3B|이 구조).{0,35}모델 학습과.{0,15}docking.{0,15}직접 사용",
    }
    seen=set()
    for loc,text in blocks:
        for label,pat in bad.items():
            if re.search(pat,text,re.I):
                errors.append(loc+" — "+label)
        if "문단" in loc or "해석" in loc:
            for sent in re.split(r"(?<=[.!?])\s+",text.strip()):
                if len(sent)>62 and sent in seen and warnings is not None:
                    warnings.append(loc+" — 연구 문장 반복 확인")
                seen.add(sent)
    tables=[t for s in sections for t in s.get("tables",[])]
    for i,t in enumerate(tables,1):
        if t["columns"][:2]==["단계","건수"]:
            if re.search(rf"표\s*{i}(?!\d)(?:은|는|에서).{{0,35}}유사체 수와 scaffold",body,re.I):
                errors.append("최초 표와 후속 표 참조 오류")
        for j,col in enumerate(t["columns"]):
            if col.strip().lower()=="herg":
                for row in t["rows"]:
                    if "CHEMBL4931814" in str(row) and str(row[j])!="0.280":
                        errors.append("후보 hERG 표는 0.280으로 반올림")


def check_reported_counts(blocks, facts, errors):
    contract = (facts or {}).get("science_contract", {})
    order_counts = {row["activity"]: row["similarity_then_pareto"][-1]
                    for row in contract.get("selection_order", [])
                    if row["scope"] == "initial"}
    ablation_counts = {row["gate"]: row["screen"]
                       for row in contract.get("ablation", [])
                       if row["gate"] in _COUNT_MODELS}
    scopes = {(scope, method): {row["activity"]:row[method][-1]
              for row in contract.get("selection_order", []) if row["scope"] == scope}
              for scope in ("initial","followup")
              for method in ("similarity_then_pareto","pareto_then_similarity")}
    tests = {row["gate"]:row["test_selected"] for row in contract.get("ablation", [])
             if row["gate"] in _COUNT_MODELS}
    for location, text in blocks:
        if "표" not in location:
            issues = []
            _reject_misattributed_counts(text, issues, order_counts, ablation_counts,
                                        scopes if order_counts else None, tests)
            errors.extend(f"{location} — {issue}" for issue in issues)


def diagnostic_audit(data, facts, citations):
    """Optional author diagnostics. Never used for generation or acceptance."""
    errors, warnings = [], []
    sections = data["sections"]
    blocks = list(content_blocks(data))
    body = "\n".join(t for _, t in blocks)
    check_text(blocks, errors, warnings)
    check_style_advisories(blocks, warnings)
    check_course_claims(blocks, facts, errors, warnings)
    check_research(blocks, sections, citations, errors, warnings, facts)
    if 'science_contract' in facts:
        _guard('science_guard').check(blocks, sections, facts, errors)
        _guard('citation_guard').check(blocks, sections, citations, errors)
    check_quantities(blocks, facts, errors)
    tables=[(f"sections[{i}].tables[{j}]",t) for i,s in enumerate(sections[:-1])
            for j,t in enumerate(s.get("tables",[]))]
    check_tables([t for _,t in tables],facts,errors,{id(t):p for p,t in tables})
    check_references(body, sections[-1]["paragraphs"], citations.values(), errors, warnings)
    for label, pattern in [("질병·표적", r"AML|급성 골수성|DHODH|6J3B"),
                           ("방법", r"GNINA|AttentiveFP|REINVENT|ADMET-AI")]:
        if not any(re.search(pattern, text, re.I) and re.search(r"\[\d+", text)
                   for _, text in blocks):
            warnings.append(f"{label} 설명의 문헌 근거와 인용 위치 확인")
    if sections[-1].get("tables") or sections[-1].get("figures"):
        errors.append("참고문헌에 본문 자료 혼입")
    if facts["final_candidate"]["id"] not in " ".join(sections[_guard("structure").conclusion_index(sections)]["paragraphs"]):
        errors.append("결론 누락 — 후보 ID")
    if facts["final_candidate"]["canonical_isomeric_SMILES"] not in body:
        errors.append("우선 후보의 입체화학을 포함한 SMILES 누락 또는 불일치")
    for kind, prefix in (("figures", "그림"), ("tables", "표")):
        items = [item for s in sections for key,_,item in flow(s) if key == kind]
        for i, item in enumerate(items, 1):
            if not re.match(rf"^{prefix}\s*{i}\s*[.:]", item["caption"]):
                errors.append(f"{prefix} {i} 캡션 번호 불일치")
    return {"passed": not errors, "errors": list(dict.fromkeys(errors)),
            "warnings": list(dict.fromkeys(warnings))}


REFIT = re.compile(r"표적별|교차\s*표적|입체\s*민감도|chirality|chiral|MEN1|WEE1|KDM1A|ENPP1|재학습|별도\s*모델",re.I)
MATCHED = re.compile(r"동일\s*조건|단일\s*입력|11개|패널|재도킹|matched",re.I)


def check_study_numbers(blocks, facts, errors):
    """Validate unambiguous named results only. Solar handles implicit subject and comparisons."""
    studies = facts.get("posthoc",{})
    if not studies:
        return
    cohort = studies["candidate_context"]
    original = {x["id"]:x for x in cohort["original_panel"]}
    matched = {x["id"]:x for x in cohort["new_panel"]}
    names = {x["name"].casefold():x["id"] for x in matched.values()}
    labels = {"logS":"Solubility_AqSolDB","AttentiveFP":"AttentiveFP","ExtraTrees":"ExtraTrees",
              "CNNaffinity":"CNNaffinity","CNNscore":"CNNscore","AMES":"AMES",
              "hERG":"hERG","DILI":"DILI","logP":"logP"}
    for where,text in blocks:
        for sentence in re.split(r"(?<=[.!?])\s+|\n+",text):
            ids = {names.get(v.casefold(), v) for v in re.findall(
                r"CHEMBL\d+|M2M_\d+|teriflunomide|brequinar", sentence,re.I)}
            if len(ids)!=1 or REFIT.search(sentence) or re.search(r"차이|증가|감소|변화|범위|기준값|이상|이하|미만|초과|대비|비교군|Δ",sentence):
                continue
            ident = next(iter(ids))
            if ident not in matched:
                continue
            for name,field in labels.items():
                result = re.search(rf"{name}(?:\s*예측)?(?:\s*pIC50)?(?:는|은|가|이)?\s*[:=]?\s*([−-]?\d+\.\d+)",sentence,re.I)
                if not result:
                    continue
                candidates = [matched[ident]]
                prior = original.get(ident,{})
                if field in prior:
                    if re.search(r"최초\s*선별|기존\s*대표|다중\s*상태",sentence):
                        candidates = [prior]
                    elif not MATCHED.search(sentence):
                        candidates.append(prior)
                if not any(rounded_equal(result[1],x[field]) for x in candidates):
                    values = " / ".join(str(x[field]) for x in candidates)
                    errors.append(f"{where} — {ident} {name} 근거값 {values}")


def check_precision_claims(blocks, facts, errors):
    """Check a few high-impact, explicitly labelled claims.

    This intentionally does not require any claim to appear.  It only blocks a
    report when an endpoint, denominator, or decision role is stated clearly
    enough to compare with the frozen experiment evidence.
    """
    course = (facts or {}).get("course", {}).get("holdout_enrichment", {})
    enrichment = {
        (model.casefold(), int(row[0])): {"k": int(row[1]), "hits": int(row[2])}
        for model, rows in course.get("models", {}).items() for row in rows
    }
    decision = (facts or {}).get("decision_evidence", {})
    stereo = decision.get("stereo_sensitivity", {})
    candidates = decision.get("candidate_comparison", {})
    references = decision.get("reference_observed_pIC50", {})
    context = (facts or {}).get("posthoc", {}).get("candidate_context", {})
    contrasts = {row["id"]: row for row in context.get("original_contrasts", [])}

    endpoint_patterns = {
        "PAMPA_NCATS": r"PAMPA(?:[_\s-]*NCATS)?",
        "CYP3A4_inhibition_score": r"CYP3A4(?:\s*(?:inhibition|억제)(?:\s*(?:score|점수))?)?",
        "CYP2D6_inhibition_score": r"CYP2D6(?:\s*(?:inhibition|억제)(?:\s*(?:score|점수))?)?",
    }
    model_aliases = {"attentivefp": "AttentiveFP", "extratrees": "chiral_ExtraTrees"}
    for where, text in blocks:
        stereo_context = bool(re.search(r"입체|stereo|이성질체|isomer", text, re.I))
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
            units = decision.get("scaffold_units", {})
            if units and re.search(r"(?:동일(?:한)?|같은)\s*(?:scaffold|골격)(?:는|은|가|이)?\s*\d+\s*종", sentence, re.I):
                errors.append(f"{where} — 부모와 동일한 scaffold를 가진 분자는 "
                              f"{units['molecules_sharing_parent_scaffold']}개, 서로 다른 scaffold는 "
                              f"{units['distinct_nonempty_scaffold_types']}종이다. 분자 수를 종류 수로 쓰지 않는다.")
            # Count membership of the front only when the text explicitly says
            # the alternative's dominators survived. Mere dominance is distinct.
            alt = decision.get("pareto_explanation", {}).get("candidates", {}).get("CHEMBL5952135", {})
            surviving = re.search(
                r"(?:대안|CHEMBL5952135)(?:을|를)?\s*지배한\s*(\d+)\s*개\s*(?:물질|구조|화합물)?"
                r"(?:이|가|은|는)?\s*(?:모두\s*)?(?:먼저\s*|첫\s*Pareto\s*집합에\s*)남(?:아|았)", sentence, re.I)
            if (surviving and "dominators_on_first_front" in alt
                    and int(surviving[1]) != alt["dominators_on_first_front"]):
                errors.append(f"{where} — 대안을 지배한 {alt['dominating_compounds']}개 중 첫 Pareto 집합에 남은 수는 "
                              f"{alt['dominators_on_first_front']}개다. 대안 제외 원인은 지배 물질의 존재다.")
            # Top 1/5/10 are percentages in this study.  Only EF/ranking
            # sentences are inspected, so an ordinary "top five candidates"
            # statement is outside this check.
            model = re.search(r"(AttentiveFP|ExtraTrees|ChemBERTa|Chemprop)", sentence, re.I)
            rank = re.search(r"상위\s*(1|5|10)\s*(%|개)", sentence)
            ratio = re.search(r"(\d+)\s*/\s*(\d+)", sentence)
            explicit_ef = bool(re.search(r"(?:\bEF\b|Enrichment\s*Factor|농축)", sentence, re.I))
            study_rank = bool(model and rank and ratio
                              and (model[1].casefold(), int(rank[1])) in enrichment)
            if explicit_ef or study_rank:
                wrong = rank if rank and rank[2] == "개" else None
                if wrong:
                    errors.append(f"{where} — 상위 {wrong[1]}%를 개수로 표기함")
                percent = re.search(r"상위\s*(1|5|10)\s*%", sentence)
                if model and percent and ratio:
                    expected = enrichment.get((model[1].casefold(), int(percent[1])))
                    if expected and (int(ratio[1]), int(ratio[2])) != (expected["hits"], expected["k"]):
                        errors.append(
                            f"{where} — {model[1]} 상위 {percent[1]}%는 "
                            f"{expected['hits']}/{expected['k']} 근거값")

            # A threshold crossing is different from merely having an isomer
            # above pIC50 6.  Validate only an explicit above-threshold count.
            for alias, key in model_aliases.items():
                if not stereo_context or alias not in sentence.casefold() or key not in stereo:
                    continue
                if re.search(r"가로지|cross|통과\s*여부|판정(?:이|을)?\s*(?:달라|변)", sentence, re.I):
                    continue
                # Bind quantifiers to individual clauses, not the whole sentence.
                # A following "all isomers" must not relabel the preceding "any".
                if len([k for k in model_aliases if k in sentence.casefold()]) > 1:
                    continue
                seen_threshold = False
                for clause in re.split(r"[,;(，](?!\d)", sentence):
                    explicit = bool(re.search(r"pIC50\s*6\b|pIC50\s*6[을를]", clause, re.I))
                    if not explicit and not (seen_threshold and re.search(r"이성질체|isomers", clause, re.I)):
                        continue
                    seen_threshold |= explicit
                    above = re.search(
                        r"(?:pIC50\s*)?6(?:을|를)?\s*(?:초과(?:한|하는)?|넘(?:은|는|는다고)?|이상(?:인)?)"
                        r"([^\d]{0,20})(\d+)\s*개", clause, re.I)
                    if not above:
                        continue
                    if "교차" in above[1]:
                        field = "threshold_crossings"
                    elif re.search(r"모든\s*(?:열거된\s*)?(?:입체)?이성질체|all\s+isomers", clause[:above.end()], re.I):
                        field = "all_isomers_above_6"
                    else:
                        field = "any_isomer_above_6"
                    if field in stereo[key] and int(above[2]) != int(stereo[key][field]):
                        scope = {"threshold_crossings":"기준 교차", "all_isomers_above_6":"모든 이성질체 초과",
                                 "any_isomer_above_6":"하나 이상 이성질체 초과"}[field]
                        errors.append(f"{where} — {key} pIC50 6 {scope} 화합물은 {stereo[key][field]}개")
            if (stereo_context and re.search(r"우선\s*7개", sentence)
                    and re.search(r"pIC50\s*6(?:을|를)?\s*(?:초과|넘|이상)[^\d]{0,20}0\s*개", sentence)):
                errors.append(f"{where} — 우선 7개의 pIC50 6 초과 수와 threshold crossing 0개를 구분")

            # The saved inhibitor observations are already transformed pIC50
            # summaries.  A bare IC50 label reverses the scale interpretation.
            for reference in references.values():
                name, value = str(reference["name"]), reference["median"]
                number = re.search(rf"{re.escape(name)}[^.。]{{0,100}}?([0-9]+\.[0-9]+)", sentence, re.I)
                if (number and rounded_equal(number[1], value)
                        and re.search(r"(?:중앙값|median)", sentence, re.I)
                        and re.search(r"(?<!p)IC50", sentence, re.I)):
                    errors.append(f"{where} — {name} {number[1]}는 관측 pIC50 중앙값")

            ids = set(re.findall(r"CHEMBL\d+|M2M_\d+", sentence, re.I))
            if len(ids) != 1:
                continue
            ident = next(iter(ids)).upper()
            delta = re.search(r"(?:Δ\s*logS|logS[^.。]{0,18}(?:차이|변화))[^−\-\d]{0,12}([−-]?\d+\.\d+)", sentence, re.I)
            if delta and ident in contrasts:
                expected = contrasts[ident].get("Solubility_AqSolDB")
                if expected is not None and not rounded_equal(delta[1], expected):
                    errors.append(f"{where} — {ident} ΔlogS 근거값 {expected}")
            if ident not in candidates:
                continue
            for field, pattern in endpoint_patterns.items():
                result = re.search(
                    rf"{pattern}(?:\s*(?:예측\s*)?(?:score|점수|값))?"
                    rf"(?:는|은|가|이)?\s*[:=]?\s*([−-]?\d+\.\d+)", sentence, re.I)
                if result and not rounded_equal(result[1], candidates[ident][field]):
                    errors.append(f"{where} — {ident} {field} 근거값 {candidates[ident][field]}")


def audit(data, facts, citations):
    """Delivery checks. Only attributable numerical, placement and decision conflicts block."""
    errors, warnings = [], []
    sections = data["sections"]
    blocks = list(content_blocks(data))
    original = [(loc, t) for loc,t in blocks if not REFIT.search(t)]
    check_quantities(original, facts, errors)
    check_study_numbers(blocks, facts, errors)
    check_precision_claims(blocks, facts, errors)
    if facts.get("science_contract"):
        check_reported_counts(blocks, facts, errors)
        _guard('science_guard').check_reversed_count(sections, errors, facts['science_contract'])
    # Registered cells are injected from the verified experiment. Check values
    # when present, without turning an omitted table or wording into an error.
    tables = [(f"sections[{i}].tables[{j}]",t) for i,s in enumerate(sections[:-1])
              for j,t in enumerate(s.get("tables",[]))]
    issues = []
    check_tables([t for _,t in tables],facts,issues,{id(t):p for p,t in tables})
    errors.extend(e for e in issues if e.startswith("sections["))
    for path,t in tables:
        for spec in facts.get("science_contract",{}).get("required_tables",[]):
            if t["columns"] != spec["columns"]:
                continue
            expected = {row[0]:row for row in spec["rows"]}
            for i,row in enumerate(t["rows"]):
                ref = expected.get(row[0])
                if ref is None:
                    continue
                for j,(value,actual) in enumerate(zip(row[1:],ref[1:]),1):
                    raw = str(value).replace(",","").replace("−","-").strip()
                    if _key(raw)==_key(actual):
                        continue
                    if _number(raw) is not None and _number(actual) is not None and rounded_equal(raw,actual):
                        continue
                    errors.append(f"{path}.rows[{i}][{j}] — {row[0]} {t['columns'][j]} 근거값 {actual}")
    if "validation_contract" in facts:
        paths = [f.get("path","") for s in sections for f in s.get("figures",[])]
        for stem in ("domain_validation","resource_profile"):
            if sum(p.endswith(stem+".png") for p in paths)!=1:
                warnings.append("권장 그림 배치 확인 — "+stem)
    if sections[-1].get("tables") or sections[-1].get("figures"):
        errors.append("참고문헌에 본문 자료 혼입")
    for kind,prefix in (("figures","그림"),("tables","표")):
        items = [x for s in sections for key,_,x in flow(s) if key==kind]
        for n,x in enumerate(items,1):
            if not re.match(rf"^{prefix}\s*{n}\s*[.:]",x["caption"]):
                warnings.append(f"{prefix} {n} 캡션 번호 불일치")
    priority = facts["final_candidate"]["id"]
    idx = _guard("structure").conclusion_index(sections)
    paragraphs = sections[idx]["paragraphs"]
    where = f"sections[{idx}].paragraphs"
    if not any(re.search(rf"(?<![A-Za-z0-9]){re.escape(priority)}(?!\d)",s) for s in paragraphs):
        errors.append(f"{where}[0] — 결론 누락 — 최초 조건의 우선 후보 {priority}")
    for i,para in enumerate(paragraphs):
        for sent in re.split(r"(?<=[.!?])\s+",para):
            stated = re.search(
                r"(?:(?:최초|원래|기본)\s*(?:선별의?\s*)?(?:최종\s*)?우선|"
                r"(?:최종|1차)\s*우선)\s*후보(?:는|로|가|인|에)?\s*"
                r"(CHEMBL\d+|M2M_\d+)", sent)
            if (stated and stated[1] != priority
                    and not re.search(
                        r"가정|바꾸|변경|조건에\s*따라|활성\s*목적|역순|순서|"
                        r"대안(?:적)?\s*(?:조건|시나리오)|아니|아닌|대신", sent)):
                errors.append(f"{where}[{i}] — 최초 우선 후보 근거값 {priority}")
    return dict(passed=not errors,errors=list(dict.fromkeys(errors)),warnings=warnings)
