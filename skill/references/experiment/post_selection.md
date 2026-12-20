# 최초 선별 이후의 비교 근거

보고서 준비는 저장된 수치와 그림을 읽는다. [등록 목록](../../scripts/posthoc.py)과 [해시](../../../experiment/reproduction.json)가 경로와 버전을 고정한다. 원래 선별의 기준, 다중 상태 대표 pose, 최초 우선 후보는 그대로 유지한다. 아래는 분석 자체를 별도 사본에서 검산할 때의 설명이다.

## 과제 목표 3·4와 추가 분석

| 질문 | 원자료 및 계산 | 보고서 근거 |
|---|---|---|
| 기존 억제제와 비교했을 때 어떤 장단점이 있는가 | ChEMBL의 사람 DHODH 자료에서 brequinar와 teriflunomide의 단일 성분 구조 및 pIC50 관측치를 읽는다. 두 약물 모두 pIC50 관측 범위가 1을 넘어 정제 학습 자료에서 제외됐다. 최초 후보·대안·후속 7개와 함께 고정 활성 모델, ADMET-AI, GNINA를 실행했다. | [동일 조건 비교](../../../experiment/candidate_context/comparison.csv) |
| 최초 후보가 대안보다 먼저 남은 직접 원인은 무엇인가 | 두 후보 모두 최근접 학습 Tanimoto 0.40을 통과한다. AttentiveFP를 활성 목적으로 사용한 여섯 목적에서 CHEMBL4931814의 지배 구조는 0개, CHEMBL5952135의 지배 구조는 8개다. 이 8개의 Tanimoto 최댓값은 0.285714이므로 유사도를 먼저 적용하면 모두 제외되고 두 후보가 반대 순서 집합에 남는다. | [최초 Pareto 입력](../../../experiment/expanded_screen/outputs/pareto_scenarios.csv), [순서 민감도](../../../experiment/robustness/order.csv) |
| 최초 후보의 흡수·대사 예측은 어떤가 | CHEMBL4931814의 PAMPA_NCATS 0.983541, CYP3A4_Veith inhibition 0.051148, CYP2D6_Veith inhibition 0.020092를 보조 예측으로 읽는다. 이 값들은 최초 탈락 gate가 아니며 실측 투과도·대사율이 아니다. | [선별 전 후보 자료](../../../experiment/expanded_screen/outputs/selected_for_structure_preparation.csv) |
| 결정 구조의 접촉이 어느 정도 보존되는가 | 기존 ProLIF 원자쌍을 잔기 및 잔기–유형 쌍으로 각각 중복 제거한다. 기준 리간드 B5O와 교집합 크기를 합집합 크기로 나눈다. 원자쌍 개수와 최단 접촉 거리는 별도 열이다. | [접촉](../../../experiment/candidate_context/contacts.csv) |
| 후속 탐색에서 어떤 항목이 개선됐는가 | 기존 선별 자료에서 유사체별 예측값에서 최초 후보 값을 뺀다. 여섯 목적은 AttentiveFP·CNNaffinity·logS 증가, AMES·hERG·DILI 감소다. ΔlogS 같은 차이는 Δ 또는 ‘차이’로 표시해 유사체의 절대 예측값과 구분한다. | [변화량](../../../experiment/candidate_context/analogue_deltas.csv) |
| 다른 표적의 예측은 어느 범위에서 참고할 만한가 | 5개 표적별 독립 모델과 scaffold 5-fold 검증을 사용한다. 전체 학습 집합 최근접 구조 유사도를 같이 보고한다. 표적 간 예측 차이를 선택성 배수로 환산하지 않는다. | [45개 예측](../../../experiment/selectivity/candidate_cross_target_predictions.csv) |
| AML 세포주의 DHODH 의존성은 어떤가 | DepMap 22Q2의 DHODH gene effect를 모델 ID로 연결한다. AML과 기타 혈액암, 비혈액암을 비교한다. 질환명 Unknown과 Non-Cancerous를 제외한다. 두 순위 검정은 Holm 보정하고 중앙값 차이의 bootstrap 구간과 구별한다. | [세포주](../../../experiment/aml_public/dhodh_depmap22q2.csv), [비교](../../../experiment/aml_public/summary.json) |
| 입체화학 미지정에 얼마나 민감한가 | 입체 미지정 유사체별 이성질체의 pIC50 범위와 6 기준 양쪽에 예측이 있는지 확인한다. frozen AttentiveFP의 6개와 chiral ExtraTrees의 2개는 기준을 넘은 전체 수가 아니라 이성질체에 따라 판정이 바뀐 수다. 후속 우선 7개 중 미지정 M2M_0001과 M2M_0009는 frozen AttentiveFP의 모든 열거 이성질체가 6을 넘는다. | [분자별 범위](../../../experiment/stereo_sensitivity/compound_sensitivity.csv) |

## 분석 재실행

실행 기준은 제출 루트다. 계산 환경은 Python 3.12.1, RDKit 2026.03.6, NumPy 2.4.1, pandas 3.0.5, SciPy 1.18.1, scikit-learn 1.8.0, Matplotlib 3.10.8이다. 보고서 재현에는 아래 연구용 환경을 요구하지 않는다.

- [후보 비교](../../scripts/experiment/candidate_context/analyze.py)는 `python -B skill/scripts/experiment/candidate_context/analyze.py --check`로 저장된 33개 pose, 고정 활성·ADMET 값, 최초 비교 및 접촉을 다시 집계한다. 계산 전체는 [실행 코드](../../scripts/experiment/candidate_context/reproduce.py)에 `--admet-python`으로 ADMET-AI 2.0.1 환경의 Python을 지정한다. 3D 입력은 ETKDGv3, MMFF 또는 UFF, seed 20261216을 사용한다. 재도킹은 6J3B, B5O autobox +4 Å, exhaustiveness 8, 3 modes, 동일 seed, CNNscore 최대 pose의 두 점수를 쓴다. 고정 [GNINA 이미지](../../../experiment/docking_controls/metadata.json)와 GPU가 필요하다. 다른 GPU에서의 재계산은 부동소수점·pose 변동을 고려해 원래 결과와 별도로 저장한다.
- [표적별 모델](../../scripts/experiment/selectivity/run.py)은 5개 정제 CSV로 적합과 검증을 다시 수행한다. [검산](../../scripts/experiment/selectivity/verify.py)은 저장된 자료를 읽는다.
- [공개 세포주 분석](../../scripts/experiment/aml_public/analyze.py)은 `--check`로 작은 CSV에서 검산한다. 원본까지 확인하려면 summary.json의 두 ExperimentHub RDA를 별도 폴더에 내려받고 [추출기](../../scripts/experiment/aml_public/extract.py)에 그 폴더를 전달한다. pyreadr 0.5.9로 원본 MD5를 대조한 뒤 DHODH만 추출한다. 위 분석 코드에 `--input-dir`로 추출 폴더를 지정한다.
- [입체이성질체 분석](../../scripts/experiment/stereo_sensitivity/reproduce.py)은 전수 열거, 추가 회귀 모델 적합과 고정 AttentiveFP 추론을 실행한다. 두 연구의 고정 GNN 추론은 [Linux Python 3.11 의존성](../../scripts/gnn-requirements.lock.txt)을 설치한 로컬 이미지 `dhodh-validation:20261216`을 사용한다. 이미지 자체는 배포물에 포함하지 않는다.

## 그림

모든 그림은 Python Matplotlib, DejaVu Sans, 300 DPI로 작성한다. 제목을 최상단에 배치하고 본문은 11pt로 유지한다.

- [동일 조건 비교](../../scripts/experiment/candidate_context/figure.py)는 comparison.csv의 두 활성 모델, CNNscore, CNNaffinity, Solubility_AqSolDB, AMES, hERG, DILI를 ID로 정렬한다. 우선 후보·대안·기존 약물 두 종 다음에 유사체를 ID 순으로 둔다. 9.2×5.15인치, 각 열에서만 최솟값과 최댓값으로 정규화하며 청록 #82c9c3이 화살표 방향이다. 별표는 입체 미지정이다.
- 표적별 그림은 위 모델 코드의 `--figure-only`로 재작성한다. candidate_cross_target_predictions.csv의 두 후보 pIC50과 학습 유사도, scaffold_5fold_metrics.csv의 RMSE를 모델 순서로 배치한다. 9.4×3.7인치, 적색 #D62728과 청색 #0072B2, 빈 원은 구조 유사도 0.40 미만이다.
- 세포주 그림은 위 분석 코드가 depmap_id별 dependency와 comparison_group을 사용한다. 8×4.8인치, AML·기타 혈액암·비혈액암 순서로 #C62828, #4472C4, #9E9E9E를 사용한다. 각 점은 세포주 하나이고 수평 분산 seed는 20261219다.

