# 실제 계산 결과 모음

계산 자료는 제출 루트의 [experiment](../../../experiment)에 있고, 실험 코드는 [실행 폴더](../../scripts/experiment)에 있다. 아래 자료 경로는 experiment를 기준으로 한다. [보고서 재현 스킬](../../SKILL.md)에서 시작한다.

## 제출용 최신 결과

최신 선별은 [확대 실행](expanded_screen/README.md)을 기준으로 한다. `research_analysis/`에는 후보별 예측과 추가 모델 비교, `integrity_20261213/`에는 무효 상태 제외 내역을 둔다. 실행 환경은 [환경 설명](research_analysis/ENVIRONMENT.md)에 분리했다. 아래 초기 분석의 그림 6개 대신 [최종 그림 4개](../../../experiment/figures/dhodh/index.json)를 사용한다.

| 확인할 내용 | 위치 |
|---|---|
| 초기 필터 판정과 확대 분석 재현 | `expanded_screen/filters/`, `expanded_screen/inputs/` |
| 3D 준비 탈락 사유와 수용체 | `expanded_screen/inputs/parents_without_verified_state.csv`, `expanded_screen/inputs/receptor/` |
| 확대 선별 예상값과 실제 재계산 | `expanded_screen/expected/`, `expanded_screen/outputs/` |
| 최종 후보에서 출발한 별도 Mol2Mol 실험 | `generated/seeded/` |
| 변경 감지용 SHA-256 | `reproduction.json` |

## 초기 표본 분석과 공통 자료

전체 ChEMBL ADMET 원자료는 제출본에 중복 저장하지 않는다. 이 프로젝트에는 보고서 재현에 필요한 필터 요약·고정 표본과 생성분자 ADMET 결과가 있다. 선택적 전체 원자료 재계산은 사용자가 별도로 제공한 원자료 경로와 전용 환경이 있을 때만 수행하며, 상위 폴더의 존재를 가정하지 않는다.

최종 타겟: **인간 DHODH 억제 — 급성 골수성 백혈병의 분화 유도 가능성 탐색**. 5개 타겟을 비교한 결정은 `target_decision.md`와 `target_comparison.csv`에 있다.

| 결과 | 위치 |
|---|---|
| 5개 타겟 원자료·정제 비교 | raw/, training/*_curated.csv, target_comparison.csv |
| 290만 행 ADMET 집계·필터 민감도 | screening/admet_funnel.json, filter_config.json, histograms.json |
| 실제 AttentiveFP 학습·시험 예측 | training/DHODH_predictions.csv, metrics.json, learning_curves.csv |
| 모델 가중치 | models/attentivefp_seed*.pt, ecfp_extratrees.joblib |
| 28,289개 ChEMBL 구조의 GNN 예측 | screening/chembl_gnn_predictions.csv |
| 실제 REINVENT 출력·새 구조 비율 | generated/reinvent_raw.csv, generated_unique.csv, diversity_summary.json |
| 1,947개 생성분자의 ADMET 계산 | generated/admet/predictions.csv |
| ADMET 통과 생성분자 318개의 GNN 예측 | screening/generated_gnn_predictions.csv |
| 100개 골격의 도킹 우선순위 | screening/docking_priority_100.csv |
| 분자 다양성·공간 투영 | screening/diversity_metrics.csv, chemical_space_pca.csv |
| 보고서용 그림 6개 | figures/ |
| 단백질·리간드 좌표와 도킹 준비 상태 | structures/ |
| 입력 해시·검증 결과 | source_inventory.json, [재현 입력 해시](../../../experiment/reproduction.json), [근거 목록](../../../experiment/manifest.json), verification.json |

**도킹 우선순위는 최종 신약 후보가 아니다.** GNINA 실행 산출물은 `gnina_screen/`에 있으며 100개 우선순위 실행과 더 큰 별도 실행을 구분한다. `gnina_screen/README.md`와 `final_validation.json`에서 사용한 입력, 상태/부모 분모, 누락 여부, 구조·점수 한계를 먼저 확인한다. 도킹 점수는 실험 효능이 아니다.

실험을 설명할 때 전량 ADMET 적용(2,897,819행), 타겟 모델 표본, REINVENT 평가 표본, GNINA 상태·부모 분모를 구분한다. REINVENT의 '새 구조'는 제공된 ChEMBL 성공 canonical 목록과의 비교 결과이며 PubChem·특허 신규성은 아니다. 생성분자는 무조건 prior sampling으로 만들었으며 타겟에 맞춰 강화학습한 결과가 아니다.

GNN 시험 RMSE 약 1.05 pIC50는 여전히 큰 오차다. ECFP ExtraTrees가 약 0.97로 더 낮았다. 높은 예측값만으로 정렬한 최초 목록은 학습구조와 다른 분자가 많아, 근접군 60개·ChEMBL 탐색군 20개·생성 탐색군 20개로 분리했다. 이 변경 이력은 selection_summary.json에 보존했다.

재현 명령과 환경: `../deep/experiment_workflow.md`. 최종 보고서는 [최상위 지침](../../SKILL.md)에 따라 Upstage Solar Mini 4.5 MAX가 최대 컨텍스트 512K로 작성·교정·검증한다. 과거 실험 기록의 이전 모델 표기는 실행 설정에 사용하지 않는다. 이 README는 실험 파일 안내이며 최종 보고서 본문이 아니다.

## 환경 경계

| 범위 | 환경 | 제출 재현에서의 역할 |
|---|---|---|
| 보고서·저장 결과 검산 | `skill/scripts/requirements-windows.lock.txt` | 기본 경로. `skill`과 `experiment`만 사용한다. |
| AttentiveFP 재학습 | `skill/scripts/gnn-requirements.lock.txt` | 선택적 원시 재계산. 별도 Python 환경에서 실행한다. |
| Mol2Mol 재생성 | `skill/scripts/mol2mol-requirements.txt` | 선택적 원시 재계산. 저장 prior와 명시한 REINVENT4 환경을 사용한다. |
| ChemBERTa·Chemprop·DataSAIL·PoseBusters·ProLIF | `research_analysis/ENVIRONMENT.md`와 각 실험 README | 선택적 추가 실험. 필요한 패키지를 활성 환경에 설치하거나 `DHODH_LOCAL_RUNTIME`으로 전용 번들 위치를 명시한다. |

외부 원자료, 전용 패키지 번들 또는 과거 predock 입력이 없으면 해당 선택 실험을 건너뛰고 저장 결과 검산만 수행한다. 스크립트는 상위 폴더에서 자료를 자동 탐색하지 않는다.


## 04 이후 추가 실험

[robustness](robustness/README.md)는 목적·순서·임계값 분석, ablation, ChEMBL 표준화 및 DataSAIL, 새로운 동일 예산 분자 생성을 포함한다. [validation_cv](validation_cv/README.md)는 scaffold·assay 각각 5-fold와 적용 범위, [benchmark](benchmark/README.md)는 장치별 시간 및 메모리, [docking_controls](docking_controls/README.md)는 실측 대조군과 B5O, PoseBusters, ProLIF 근거다. [validation_figures](../../../experiment/validation_figures/index.json)의 제목·집계·코드와 [압축 근거](../../../experiment/validation_figures/evidence.json)가 보고서 요청에 전달된다.

numeric_replay/에는 2,899,766행의 물성·용해도·독성 예측 필수 연속값 9열을 float64로 보존한다. 최초 row key와 순서는 expanded_screen/filters/filter_flags.csv.gz에 연결하고 성공 여부와 필요 필드의 유한값 여부를 따로 저장했다. 일반 실행은 원본 5.72GB 파일을 요구하지 않는다. 아카이브를 재구축할 때만 별도 복사본에서 python -B skill/scripts/numeric_replay.py --extract <ChEMBL 원본 predictions.csv 경로>를 실행한다. 두 출처의 SHA-256과 모든 행의 ID, 입력 순서 및 마스크를 대조한 후 분할 저장한다. 원본 모델 추론이나 전체 보조 endpoint의 재계산은 별도 범위다.
