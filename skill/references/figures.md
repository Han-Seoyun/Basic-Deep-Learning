# Solar Mini 4.5용 DHODH 차트 규약

아래 기본 그림과 후속 평가 그림 중 논증에 필요한 자료를 골라 등장 순서로 번호를 붙인다. Matplotlib 제목과 설명은 한국어 문장에 영어 전문용어의 원문 표기를 유지한다. Solar Mini 4.5는 각 그림 아래에 번호, 분모, 범위와 짧은 근거 식별자를 포함한 한국어 캡션을 새로 작성한다. 그림 제목을 반복하거나 같은 수치를 본문에 나열하지 않는다. 초기 선별 건수와 REINVENT 범위는 작은 표 하나로 제시한다. 비교 화합물 5개는 모델 차이를 해석하는 데만 사용한다. 탐색적 최종 우선순위는 하나다.

## 오프라인 재현

skill/과 experiment/가 있는 디렉터리에서 `python skill/scripts/figures.py`를 실행한 다음 `python skill/scripts/check_figures.py`를 실행한다. 두 번째 명령은 임시 저장소에서 다시 렌더링한 결과를 PNG 4개 및 index.json과 비교하고 공개 수치를 검사한다. CPython 3.12.1과 skill/scripts/requirements-windows.lock.txt의 버전을 사용한다. 한국어 차트 글꼴은 `C:/Windows/Fonts/malgun.ttf`의 맑은 고딕으로 고정한다. 체크아웃 시 원본 바이트를 보존한다. 장비, 글꼴 래스터라이저 또는 패키지가 달라지면 PNG 해시도 바뀔 수 있으므로 기준 파일을 교체하기 전에 차이를 검토한다.

모든 PNG와 index.json은 experiment/figures/dhodh/에 있다. 별도 표기가 없는 아래 입력 이름은 experiment/research_analysis/ 기준이다. 함수는 skill/scripts/figures.py에 있다. UTF-8 CSV를 읽고, 비어 있지 않은 고유 키를 요구하며, 키 오름차순으로 정렬하고 유한하지 않은 플롯 수치를 거부한다. 행을 대치하거나 조용히 버리지 않는다. 모화합물 열은 id를 기준으로 experiment/integrity_20261213/parent_scores_valid.csv와 일치시킨다. 포즈 조인에는 best_state_id를 유지한다. index 입력에는 원본과 코드의 SHA-256을 기록한다. Solar는 이미지 픽셀 대신 파일 설명을 받으므로 수치는 index.summary를 사용한다.

| PNG 및 함수 | CSV 필드 | 분석 및 읽기 순서 |
|---|---|---|
| 01_models.png · models | test_similarity_error_diagnostics.csv · chembl_id, split, pIC50, gnn_mean, ecfp_extratrees, chemberta_pred_pIC50, chemprop_pred_pIC50 | Require 253 test rows. Measured x, predicted y, common limits 3.5–10.5, identity line. RMSE = square root of mean squared residual over identical rows. Display AttentiveFP, ECFP ExtraTrees, frozen ChemBERTa + Ridge, Chemprop in that order. No external validation claim. |
| 02_selection.png · selection | pareto_scenarios.csv · id, gnn_pIC50_mean, best_CNNaffinity, Solubility_AqSolDB, AMES, hERG, DILI, nearest_train_tanimoto, ecfp_extratrees_pIC50, front_activity, front_activity_docking, front_activity_admet, front_activity_docking_admet, domain_and_agreement | Maximize the first three objectives and minimize the three toxicity scores. A competitor dominates if no worse in every included objective and strictly better in at least one. Recompute each front over 2,507 parents independently. Activity alone, plus docking, plus ADMET instead of docking, and all six yield 1, 5, 39 and 433. Plot the full front against similarity. Intersect it with similarity ≥0.40 and absolute GNN–ExtraTrees difference ≤1.5 pIC50. Explain sensitivity to the heuristic cutoff given the priority's similarity of 0.405. |
| 03_candidates.png · compare | pareto_scenarios.csv · id, best_state_id, best_CNNscore, best_CNNaffinity, nearest_train_tanimoto, gnn_pIC50_mean, ecfp_extratrees_pIC50. candidate_three_models.csv · id, chemberta_pred_pIC50. posebusters_representatives.csv · state_id and all 22 consecutive Boolean columns from mol_pred_loaded through volume_overlap_with_waters, enumerated in index.summary.pose_checks | Require matching IDs across files. Priority first, then top five by descending CNNscore with id ascending for ties. Circle, square and triangle identify the three models in legend order. The segment spans predictions, not a confidence interval. Pose QC requires all 22 checks on that representative state. 2,208 of 2,507 pass. QC is a diagnostic separate from Pareto membership. |
| 04_structure.png · structure | pareto_scenarios.csv · id, source, canonical_smiles, Solubility_AqSolDB, AMES, hERG, DILI | Use the unique intersection from 02. Parse the parent SMILES with RDKit, preserve stereochemistry, draw into a Matplotlib panel. Show formula, average molecular mass, calculated logP and TPSA followed by predicted logS and endpoint scores. Distinguish the parent from its docked state. Discuss the fluorophenoxy group, stereocentre and fused nitrogen heterocycle without inferring a binding mechanism. |

## 고정 표현 규칙

Agg, 흰색 10 × 4.5인치 캔버스, 300 dpi, 3000 × 1350픽셀로 고정한다. 맑은 고딕, 좌측 상단 18pt 굵은 그림 제목, 11pt 부제와 기본 라벨, 10pt 범례 및 비교 헤더를 사용한다. 글자는 남색 #152F47, 관측값은 파랑 #2979AD, 강조는 청록 #00796B, 기준선 또는 사각형 마커는 주홍 #BC482B, 우선순위 행은 연한 금색 #FFF1C9로 표시한다. 색상과 함께 읽을 수 있는 라벨과 기호를 유지한다. 축에는 측정량과 단위를 표시한다. 개수는 정수, 점수와 RMSE는 소수점 셋째 자리, 계산 연속 기술자는 소수점 둘째 자리까지 표시한다. 반올림 전에 기준을 적용한다. 문서 본문은 11pt로 두고 캡션은 해당 그림에 붙여 배치한다.

## 후속 평가 그림

`skill/scripts/analogue_figures.py`가 만드는 `experiment/analogue_evaluation/`의 01_activity_admet.png와 02_docking_scaffolds.png는 각각 활성·ADMET 예측과 docking·scaffold 비교에 활용한다. summary.json, analogue_results.csv, scaffold_summary.csv와 대조한다. 유사체 수와 골격 수의 단위를 구분하고 최초 선별과 후속 평가를 분리한다.


## 04 이후 추가 검증 그림

`python -B skill/scripts/validation_figures.py`는 experiment/validation_figures에 차트와 입력 색인, 계산 근거를 만든다. `--check`는 임시 저장소에서 동일한 계산을 반복해 PNG 및 JSON SHA-256을 대조한다. 현재 환경은 Windows Malgun Gothic, 본문 글자 11, 그림 맨 위 suptitle 18 bold, 300 dpi, 가로 10.6인치, 파랑 #2979AD, 청록 #00796B, 강조 #BC482B다. 축은 지표별 단위와 분모를 명시한다. 원자료로 판정한 뒤 수치만 반올림한다. 색뿐 아니라 위치, 마커, ID 또는 축 눈금으로 구분한다. 실제 제출에는 모든 그림을 넣을 필요가 없다. 적용 범위와 자원 측정 그림을 우선한다.

|파일과 함수|입력 파일 및 필드|처리와 해석|
|---|---|---|
|domain_validation · domain · 5.25인치|validation_cv/oof_predictions.csv 중 validation_mode, nearest_inner_train_tanimoto, pIC50, attentivefp_mean, extratrees. candidate_uncertainty.csv의 id, 두 예측값, global_q90. research_analysis/test_similarity_error_diagnostics.csv의 nearest_train|scaffold OOF를 [0,0.4), 이후 0.1 단위, 0.8 이상으로 나눈다. 구간별 전체 제곱오차 평균의 제곱근과 n을 유사도 오름차순으로 표시한다. 후보별 전역 절대잔차 90% 범위를 표시한다.|
|group_validation · folds · 5.08인치|validation_cv/oof_predictions.csv 중 validation_mode, outer_fold, pIC50, attentivefp_mean, extratrees|두 프로토콜 각각 fold 순서, 원자료 전체를 합친 RMSE를 별도 표시한다. 전체는 fold 평균이 아니다.|
|resource_profile · resources · 5.42인치|benchmark/benchmark.csv 중 model, device, inference_median_seconds, peak_rss_mib, peak_cuda_allocated_mib|등록 순서로 CPU와 CUDA를 표시한다. 초를 ms로 바꿔 로그축에 놓는다. RSS와 CUDA는 독립 선형축이다. CPU 행의 GPU 값은 해당 없음이다.|
|objective_order · sensitivity · 4.95인치|robustness/threshold.csv와 order.csv의 scope, activity, threshold, retained, domain_first, reverse. pareto_scenarios.csv의 front_activity_docking_admet 및 analogue_results.csv의 pareto_6과 nearest_train_tanimoto|AttentiveFP 목적에서 실제 값의 오름차순으로 계단선을 그린다. 0.39, 0.40, 0.41의 개수를 독립 검산한다.|
|candidate_pair · alternatives · 5.35인치|robustness/candidates.csv의 id, canonical_smiles, gnn_pIC50_mean, ecfp_extratrees_pIC50, best_CNNaffinity, Solubility_AqSolDB, DILI|RDKit 구조를 Matplotlib 축에 넣고 같은 축에 활성 예측값을 표시한다. 기존 후보와 사후 대안을 구분한다.|
|matched_sampling · matched · 4.9인치|robustness/diversity.csv의 method, seed, unique_nonparent, ring_scaffolds, IntDiv, parent_similarity|방식별 seed 오름차순으로 점을 배치하고 산술평균을 막대로 표시한다. 512회씩 3회, 중복 포함 여부는 실험 README에 명시했다.|
|docking_controls · controls · 4.5인치|docking_controls/control_scores.csv의 pIC50, CNNscore, CNNaffinity|실측 pIC50 <6, ≥7 순으로 각 20개를 배치한다. jitter seed 17, 중앙값 및 두 집단의 모든 쌍을 비교한 AUROC를 사용한다. 동점은 0.5점이다.|

추가 자료의 기존 docking_controls/docking_controls.png는 별도 분석용으로 보관하며 같은 대조군의 중복 그림을 Solar에 등록하지 않는다. 신뢰성 검증 표 1개와 최초·후속 집계표를 주제에 따라 따로 둔다. 별도의 8열 비교표로 후보 그림의 수치를 중복 제시하지 않는다.

## 상위 선별 능력과 seed 재현성

[ranking_study.py](../scripts/ranking_study.py)에서 [원자료](../../experiment/research_analysis/test_similarity_error_diagnostics.csv)의 chembl_id, split, pIC50, gnn_mean, ecfp_extratrees, chemberta_pred_pIC50, chemprop_pred_pIC50, gnn_seed17/29/43을 사용한다. training/DHODH_split.csv의 시험 ID와 대조한다. 예측 내림차순, 동점 ID 오름차순으로 정렬하고 표본 수에 1%, 5%, 10%를 곱해 올린다. 관측 pIC50 ≥ 6을 활성으로 두고 EF 및 상위 5%의 활성 수와 precision을 표시한다. seed별 상위 5% 집합의 평균 쌍별 Jaccard와 3개 집합의 교집합을 구한다.

[차트](../../experiment/ranking_study/holdout_enrichment.png)는 Matplotlib 6.732 × 4.6인치, 300 dpi, DejaVu Sans 8pt, 상단 suptitle 12.5pt 굵게, 외부 범례 7.2pt다. AttentiveFP #4477AA, ExtraTrees #228833, ChemBERTa #CC6677, Chemprop #AA3377을 쓴다. 왼쪽에 무작위 기대와 원표본 상한, 분자 단위 bootstrap 2,000회(seed 20261217)의 95% 백분위 구간을 표시한다. 오른쪽의 수치는 활성 수/선택 수와 precision이다. 하단 중앙에 문서 캡션을 둔다. 다른 환경에서 다시 그린 차트의 픽셀 차이와 수치 불일치를 구별한다. 제출 PNG와 CSV 자체의 해시는 고정한다.
