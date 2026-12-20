# CHEMBL4931814에서 생성한 유사체의 후속 계산

분석 단위는 Mol2Mol에서 생성한 262개 고유 이성질체 SMILES다. 기존 2,507개 도킹 모화합물과 433개 파레토 집합은 그대로 보존한다. 모델 출력은 실험 활성, 실제 결합 또는 안전성을 확정하지 않는다.

## 계산 결과

활성 기준과 ADMET 기준을 각각 144개가 충족했고 교집합은 81개, 34개 골격이었다. 261개 유사체에서 401개 상태와 3,609개 포즈를 얻었다. M2M_0143_s2의 산소 원자가 오류로 이 상태를 제외해 400개 상태가 남았다. M2M_0143_s1은 대표 포즈 검사를 통과했다. 전체 대표 포즈 261개 중 256개가 22개 검사를 통과했다. 3개는 내부 입체 충돌, 2개는 내부 에너지 검사에 걸렸다.

81개 중 6개 목적에 대해 비지배인 유사체가 65개였으며 학습 유사도 0.40 이상인 7개는 모두 22개 검사를 통과했다. 골격은 3종, 입체표시를 제외한 구조는 5종이다. M2M_0001·0026·0030은 원자 연결이 같고 M2M_0009는 모화합물과 원자 연결이 같지만 입체화학이 미지정이다. 유사도 기준을 0.41로 높이면 M2M_0023만 남는다. 해당 구조의 학습 유사도는 0.4146이다. 이 결과는 탐색 기준 변화에 민감하다.

## 결과 읽기

- `analogue_results.csv`에는 유사체별 분자 구조, 두 모델의 pIC50, ADMET, 대표 도킹 점수, 포즈 검사 결과와 단계별 판정을 기록한다. `id`의 숫자는 원래 생성 순번인 `first_raw_row`다. 활성 파일의 별도 연속번호는 `compound_id`이며 원본 순번과 SMILES를 함께 대조한다.
- `scaffold_summary.csv`에는 치환기를 제거해 얻은 Murcko 골격 104종별 구성원, 표본 수, 기준 통과 건수와 점수 중앙값을 기록한다. 골격별 개수는 입체표시를 포함한 원본 유사체를 기준으로 한다. 골격 자체에 별도 활성을 부여하지 않는다. 골격 90종은 표본이 1개여서 골격 간 차이의 근거로 삼기에 부족하다.
- `connectivity`는 입체표시와 동위원소 표시를 제외한 SMILES로 총 233종이다. `same_connectivity_as_parent`는 이 표현이 모화합물과 같은 2개를 표시한다. `unspecified_stereo`는 미지정 입체요소가 있음을 뜻한다. 이러한 유사체는 다른 행과 동일한 도킹 상태를 공유할 수 있다.
- `activity/activity.csv`는 262개와 대조군 1개다. `admet/predictions.csv`의 262개에는 전체 ADMET-AI 예측값이 있다. `summary.json`은 단계별 분모와 실패 건수, `exploratory_subset.csv`는 후속 집단에서 6개 목적 파레토 조건과 학습 유사도 기준을 함께 충족한 행이다. 파레토 결과는 분석 집단에 따라 달라진다.
- `docking/pose_scores.csv`에는 반환된 모든 포즈, `docking/invalid_states.csv`에는 화학 구조 검사를 통과하지 못한 상태, `docking/representatives.sdf`에는 유효 상태 중 대표 포즈를 보관한다. `docking/pose_qc.csv`는 PoseBusters의 22개 검사 결과다. 결측 도킹 점수는 0으로 채우지 않는다.

## 기준

1. AttentiveFP 3개 시드의 평균과 ECFP ExtraTrees 예측 pIC50이 모두 6 이상이고 두 값의 절대 차이가 1.5 이하여야 한다. CHEMBL4931814의 기존 두 예측값 및 학습 집합 최대 Tanimoto가 0.000001 이내에서 재현되는지 검사한다. 최근접 학습 유사도는 반지름 2, 2048비트 Morgan 지문을 사용한다.
2. 분자량 150~550, logP −1~5, 수소결합 수용체 10 이하와 공여체 5 이하, TPSA 140 이하, 예측 logS −5 이상, AMES와 hERG 각각 0.5 미만, DILI 0.7 미만을 적용한다. PAINS는 기록만 한다. `admet_failed`는 중복 사유를 모두 표시한다. 전체 예측 성공과 기준 충족을 구분한다.
3. 위 조건 충족 여부와 관계없이 262개 모두 3차원 구조 준비를 시도했다. 6J3B의 기존 수용체와 B5O 중심 상자를 유지했다. pH 7.4에서 최대 2개 상태를 생성하고 ETKDGv3와 MMFF94s를 사용했다. 259개의 399개 상태가 기존 방식의 구조 검사를 통과했다. `M2M_0106`은 셀레늄 라디칼로 MMFF 매개변수가 없어 제외했다. 이 구조의 활성·ADMET 수치도 참고용으로만 취급한다. `M2M_0172`는 인 원자의 입체표시가 SDF 변환에서 달라졌고 `M2M_0178`은 토토머 변환 후 입체중심이 달라졌다. 두 유사체는 원본 SMILES를 변경하지 않고 각각 1개 상태를 별도 도킹했다. 이 결과는 `supplement_original_SMILES`로 표시하고 표준 파레토 계산에서 제외한다.
4. GNINA 1.3.3에서 시드 17, 탐색 강도 8, 상태당 최대 9개 포즈와 CNN 재채점을 사용했다. 한 포즈라도 RDKit 원자가 등 구조 검사에 실패하면 해당 상태 전체를 제외하고 나머지 중 CNNscore가 가장 높은 포즈를 택한다. 동점이면 상태 ID, 포즈 순번 오름차순이다. CNNaffinity는 예측 친화도이며 CNNscore와 구별한다. 대표 포즈의 22개 검사 통과 여부는 별도 진단이다.
5. 표준 도킹 및 활성·ADMET 공통 기준 통과군 내에서 AttentiveFP pIC50, CNNaffinity, logS는 최대화하고 AMES, hERG, DILI는 최소화한다. 비지배 집합에서 최근접 학습 유사도 0.40 이상을 탐색 조건으로 적용한다. 0.39와 0.41도 함께 집계한다. 이 기준은 검증된 적용영역이 아니다.

## 재현

기말고사 폴더에서 실행한다. 저장된 예측과 도킹을 이용한 오프라인 재집계 및 검증은 다음 두 명령으로 가능하다. 첫 명령은 임시 폴더에서 다시 계산해 원본과 대조한다. 두 번째는 그림을 다시 그린다.

```powershell
python -B skill/scripts/analogue_summary.py --check
python -B skill/scripts/analogue_figures.py
```

새 추론은 결과 보존을 위해 별도 작업 복사본에서 진행한다. 3차원 준비 전에 `experiment/analogue_evaluation/docking`에 기존 수용체 `complex_H_review.pdb` 및 `reference_B5O.sdf`만 복사한다. 두 파일의 원본은 `experiment/expanded_screen/inputs/receptor`에 있다. GNINA는 기존 실행 로그가 있는 배치를 덮어쓰지 않는다.

| 순서 | 실행 명령 | 환경과 근거 |
|---|---|---|
| 1 | `python skill/scripts/analogue_activity.py` | Linux Python 3.11 CPU, skill/scripts/gnn-requirements.lock.txt와 activity/provenance.json의 모델 해시 |
| 2 | `python skill/scripts/deep/predict_admet.py --input experiment/generated/seeded/analogues.csv --output-dir experiment/analogue_evaluation/admet` | ADMET-AI 2.0.1 CUDA, admet/run_metadata.json의 10개 가중치와 패키지 목록 |
| 3 | `python skill/scripts/analogue_prepare.py` 다음 `python skill/scripts/analogue_supplement.py` | Python 3.12, RDKit 2025.9.6, dimorphite-dl 2.1.0, pandas, NumPy |
| 4 | `python skill/scripts/analogue_dock.py` 다음 `python skill/scripts/analogue_dock.py 3` | Docker, NVIDIA GPU, 스크립트에 고정한 GNINA 이미지와 상자, CPU 4개씩 표준 3개 배치 및 별도 배치 |
| 5 | `python skill/scripts/analogue_poses.py` | PoseBusters 0.6.5 dock, RDKit 2026.3.6, pandas. 새 추론 시 이전 qc_cache를 재사용하지 않는다. |
| 6 | `python skill/scripts/analogue_summary.py` 다음 위 검증·그림 명령 | skill/scripts/requirements-windows.lock.txt 사용 |

## 그림 생성

`skill/scripts/analogue_figures.py`는 Python Matplotlib 3.10.8, 맑은 고딕, 13 × 6.45인치, 300 DPI로 출력한다. 두 그림의 맨 위 제목은 Figure.suptitle로 설정한다.

- `01_activity_admet.png`는 analogue_results.csv의 gnn_pIC50_mean, ecfp_extratrees_pIC50, admet_pass, joint_pass와 summary.json의 admet_failure_counts_overlapping을 사용한다. 0건인 항목을 생략하고 건수 내림차순으로 표시한다. 백분율의 분모는 262개다.
- `02_docking_scaffolds.png`는 analogue_results.csv의 gnn_pIC50_mean, best_CNNaffinity, joint_pass, dock_available, pose_pass와 scaffold_summary.csv의 scaffold_id, n, joint_pass_n을 사용한다. 분자 수 내림차순으로 정렬하고 2~3개 및 1개 표본 골격은 각각 합산한다. 별표는 기존 expanded_screen/expected/pareto_scenarios.csv의 CHEMBL4931814다.

