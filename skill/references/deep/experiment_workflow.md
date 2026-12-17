# 실제 계산 워크플로 및 재현

분석 코드는 `skill/scripts/`와 `skill/scripts/deep/`에 있다. 아래 파일의 기술 설명은 실행 안내와 근거이며 최종 보고서 본문이 아니다.

## 제출 재현 범위와 선택적 원시 재계산

모든 제출 재현 명령은 `experiment/`, `skill/`, `report/`가 있는 프로젝트 루트에서 실행한다. 보고서 재현은 제출된 `skill`과 `experiment`만 사용하며, 상위 폴더나 과거 작업 폴더를 요구하지 않는다. 아래 `/tmp` 환경과 외부 원자료 경로는 과거 계산의 provenance 및 선택적 원시 재계산 안내다. 이 자료가 없어도 저장 결과 검증, 최종 선별 재계산, Solar 요청 준비에는 영향이 없다.

## 환경

GNN: Python 3.11, CPU 2 threads, DGL 1.1.3 / DGL-LifeSci 0.3.2 / PyTorch 2.2.2 / RDKit 2025.9.6. `skill/scripts/gnn-requirements.lock.txt`에 정확한 환경을 기록한다. 이 Mac에서는 외장 파일시스템의 torch 2.2.2 라이브러리가 로딩되지 않아 내부 임시 디스크의 독립 가상환경에서 실행했다. 설치된 RDKit 2026.9.2의 Murcko scaffold 호출에서 `bad any cast` 오류를 확인하여 정제 환경과 같은 2025.9.6으로 고정하고 학습부터 재실행했다. 기존 ADMET/REINVENT 환경을 변경하지 않았다.

```sh
uv venv --python 3.11 /tmp/dhodh-gnn
uv pip install --python /tmp/dhodh-gnn/bin/python -r skill/scripts/gnn-requirements.lock.txt
```

REINVENT4 4.8.24는 별도 환경. 실제 버전은 experiment/generated/environment.json. ADMET-AI 2.0.1도 별도 환경으로 실행했다. 생성 구조와 기존 ChEMBL 계산의 10개 ADMET 가중치 해시가 동일한지 검증한다. 장비·패키지 차이로 부동소수점 결과의 완전한 바이트 동일성을 보장하지 않는다.

## 저장된 데이터로 재현

1. `train_gnn.py`: experiment/training/DHODH_curated.csv → scaffold split, 3 seed AttentiveFP 및 ECFP ExtraTrees 비교, 가중치, 행별 예측, 학습 곡선. 시험 데이터로 모델 선택/튜닝하지 않는다.
2. `score_library.py`: 보존한 30,000행 표본 → 28,289개 단일 성분 고유 구조 예측. 전체 290만개에 타겟 모델을 적용했다고 쓰지 않는다. 모델은 training split만 학습했으며 validation은 체크포인트 선택, test는 평가 전용이다.
3. `score_library.py --generated`: 저장된 생성분자 ADMET 결과에 동일 필터 적용 → GNN 예측.
4. `analyze_results.py`: 두 경로 통합, 알려진 DHODH 활성 기록과 겹치는 구조 제외, 골격별 1개, ChEMBL 근접군 60 / 외삽 탐색군 20 / REINVENT 탐색군 20 도킹 우선순위, 시각화·다양성 계산·입력 상태 3D conformer 저장.

```sh
/tmp/dhodh-gnn/bin/python skill/scripts/deep/train_gnn.py
/tmp/dhodh-gnn/bin/python skill/scripts/deep/score_library.py
/tmp/dhodh-gnn/bin/python skill/scripts/deep/score_library.py --generated
/tmp/dhodh-gnn/bin/python skill/scripts/deep/analyze_results.py
```

마지막 분석 스크립트 환경은 RDKit 2025.9.6, numpy/pandas/matplotlib/scikit-learn을 사용한다. 해당 버전이 설치된 GNN 환경으로도 실행 가능하다. matplotlib 그림은 데이터에서 생성되며 LLM이 그린 수치 그래프가 아니다.

## 원자료부터 재실행

- `fetch_dhodh.py`, `curate_targets.py`: ChEMBL/RCSB 다운로드 및 5개 타겟 비교. API의 미래 버전은 달라질 수 있으므로 제출 재현에는 experiment/raw의 고정 스냅샷을 우선한다. 현재 조회 버전은 ChEMBL37.
- 정제: 인간 single-protein target, biochemical binding IC50, exact '=', nM, assay confidence=9, 명시 variant 제외, validity/duplicate flag 제외, 다성분 제외, canonical isomeric SMILES별 pIC50 중앙값. 측정 범위가 1 log 초과인 구조는 제외. 원시 레코드와 accepted_measurements를 모두 보존한다. 엄격한 single-protein 기준은 menin의 PPI 데이터를 줄일 수 있으므로 전체 타겟 연구량의 순위가 아니다.
- `screen_admet.py`: 선택적 원시 재계산에서 사용자가 명시한 ADMET predictions CSV(과거 실행 약 5.72GB)를 50,000행씩 읽는다. 저장된 입력 전체 2,897,819행을 집계하고 필터·민감도·분포·고정 seed 균일 우선순위 표본 30,000행을 만든다. 이 대형 CSV는 제출본에 포함되지 않는다. 보고서 재현은 보존한 요약과 표본으로 수행한다.
- `sample_reinvent.py --executable <reinvent>`: 저장한 PubChem prior로 seed 20261116, 2,000개 무조건 생성. RL/target fine-tuning은 수행하지 않았다. invalid/중복을 먼저 제거하지 않고 원시 출력을 보존한다.
- `curate_generated.py`: RDKit 유효성, canonical 중복, 전체 ChEMBL 성공 예측의 canonical SMILES와의 일치 여부. 기존 15개 실패 입력은 비교에서 제외한다. 미등록 구조가 REINVENT 학습/PubChem/특허에도 없다는 뜻은 아니다.
- `predict_admet.py --input experiment/generated/admet_input.csv --output-dir experiment/generated/admet`: 공식 ADMET-AI 환경에서 생성분자에 추론. `OMP_NUM_THREADS=2 MKL_NUM_THREADS=2`로 실행했다.
- `prepare_structure.py`: 원시 6J3B의 chain A, FMN/ORO 유지, 공결정 B5O 좌표/결합차수, 포켓 5Å 접촉과 box 추출. 단백질 양성자화·전하·결손·cofactor 처리가 아직 검증되지 않았으므로 docking-ready로 쓰지 않는다.

## 해석과 다음 필수 작업

- 도킹 우선순위 100개는 최종 신약 후보가 아니다. GNINA 결과를 채워야 최종 후보를 정할 수 있다.
- 3개 seed의 표준편차는 모델 간 불일치다. 검증된 신뢰구간/확률로 표현하지 않는다.
- ECFP ExtraTrees가 시험 RMSE에서 GNN보다 좋았다. 실패/약점도 비교 결과로 포함한다. GNN의 높은 순위만으로 약효를 확정하지 않는다.
- 분자 골격 다양성, 무작위 분자 쌍의 평균 Tanimoto 거리, 학습구조 최근접 유사도를 각각 구분한다. PCA는 설명용 투영이며 novelty 검증법이 아니다.
- 아래 상태 설명은 2026-11-22 당시 기록이다. GNINA 산출물이 추가됐으므로 현재 실행 집합, 재도킹 및 상태/부모 분모는 `skill/references/experiment/gnina_screen/README.md`, `summary.json`, `final_validation.json`을 기준으로 한다. 수용체/리간드 상태 검증과 최종 후보 통합 선정 여부는 별도 확인한다.

## 도구 출처

- DGL-LifeSci: https://github.com/awslabs/dgl-lifesci
- REINVENT4: https://github.com/MolecularAI/REINVENT4
- ADMET-AI: https://github.com/swansonk14/admet_ai
- RDKit: https://www.rdkit.org/
- TDC endpoint 정의: https://tdcommons.ai/single_pred_tasks/tox/ 및 https://tdcommons.ai/single_pred_tasks/adme/
- 구현 시 RDKit 절차 스킬 참고: Kassis, T., Agarwal, V., He, Y., Patel, D., & Brueckner, A. M. (2026). Scientific Agent Skills: A Library of Procedural Knowledge for Research Agents. https://doi.org/10.48550/arXiv.2609.00065 (v2 확인, 2026-11-16). 이는 타겟의 생물학적 근거가 아닌 구현 도구 출처이다.


선택적 원시 재계산에는 제출본 밖의 ChEMBL 원본, 전체 ADMET 출력, REINVENT4 또는 GNINA 설치가 필요할 수 있다. 그 위치를 상위 폴더로 가정하지 말고 실행 옵션이나 환경 변수로 명시한다. 원자료가 없으면 저장 결과 재현 경로만 실행하고 원시 재계산을 수행했다고 기록하지 않는다. 프로젝트 실험 결과와 원자료 해시는 `experiment/`의 metadata를 기준으로 추적한다.
