
# 분자 다양성 분석

출력 규격은 [`../contracts.md`](../contracts.md)다.

`01_evidence_audit.json`을 읽고 입력 해시 검증 후 `generated/diversity_summary.json`, `generation_plan.json`, 출처별 입력/출력 요약, `screening/diversity_metrics.csv`, 타겟·도킹 적용 결과를 연결한다. 입력 요청량, 반환 행, RDKit 유효 구조, 중복 제거 후 고유 구조, Murcko 골격, 각 평가 단계 도달 구조를 구분한다. 실패·다성분·중복도 흐름에 남긴다.

신규성은 실제 비교한 라이브러리, canonicalization, tautomer 처리, 실패 행, 기준 집합 및 날짜를 적는다. ChEMBL 목록과 문자열/정규화 구조가 다르다는 사실만으로 문헌·특허 신규성을 주장하지 않는다. REINVENT prior sampling과 target-conditioned/RL을 구별한다. 구조 수뿐 아니라 골격 수/분포와 평가 적용 범위를 함께 요약한다.

출력 `03_molecular_diversity.json`: 출처별 입력→유효→고유→골격→ADMET→표적 모델→GNINA 수와 정의, ChEMBL/외부 라이브러리/생성분자 간 비교 결과, 한계. 원자료가 없으면 추정하지 않고 blocker를 쓴다.

## 집계와 화학공간 검토

1. 각 라이브러리에 source_id, 버전·해시, canonicalization, salt/fragment, stereochemistry, tautomer 처리 규칙을 기록한다. 서로 다른 정규화 규칙의 수는 직접 합산하지 않는다.
2. 요청·반환·유효·고유·중복·invalid 수의 관계를 검증한다. 전체 ChEMBL 고유 수를 계산하지 않았다면 null과 미측정 사유를 쓴다. 입력 행 수를 고유 구조 수로 옮기지 않는다.
3. Murcko 골격 산출 버전과 acyclic 구조 처리, 골격 빈도·대표성, 사용 가능한 Tanimoto 분포를 함께 본다. pair sampling이면 seed, 표본 수, fingerprint 설정을 남긴다.
4. novelty_comparisons에는 reference_library/hash, query_count, normalization, overlap_count, absent_count, denominator, excluded_reference_count를 기록한다. PubChem prior에서 생성됐다는 사실과 PubChem 전체 대비 신규성 검증을 구분한다.
5. evaluation_reach는 library/run/stage별 input structure와 통과·실패·미평가 수를 정리한다. REINVENT prior sampling을 타겟 최적화로 설명하지 않는다. PCA는 투영의 표본·설정·설명 분산을 기재한다.

valid_unique_scaffold_counts는 라이브러리별 requested/returned/valid/unique/scaffolds와 각 수치 evidence를 담는다. 값이 없으면 null을 쓰고 claim_limits에 해당 주장을 제한한다. ChEMBL 대비 absent fraction과 평가 단계 도달률의 분모를 명시한다.
