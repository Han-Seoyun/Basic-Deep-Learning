# 선별 규칙·입력 구조·생성 다양성의 사후 검증

기존 시험집합, 모델 가중치, CHEMBL4931814의 선정 기록과 262개 후속 유사체는 고정했다. 추가 표본은 별도 실험이다. 아래 명령은 기말고사 폴더에서 실행한다.

## 오프라인 검산

`python -B skill/scripts/experiment/robustness/analyze.py --check`는 저장 표본에서 여섯 CSV와 요약을 임시 폴더에 다시 만들고 비교한다. 기본 실행은 이 폴더의 계산 결과만 갱신한다. 수치는 반올림하기 전에 판정한다.

|결과|입력 및 집계|
|---|---|
|order.csv, members.csv|research_analysis/pareto_scenarios.csv의 2,507개와 analogue_evaluation/analogue_results.csv에서 standard_eligible인 81개를 분리한다. 두 모델 각각, 산술평균, 최솟값의 네 가지 활성 목적을 놓고 CNNaffinity와 logS 최대화, AMES·hERG·DILI 최소화를 고정한다. 전체 Pareto 이후 similarity ≥ 0.40과 그 반대 순서를 각각 적용한다. 원래 비지배 집합에 대한 ID 일치 검사도 수행한다.|
|threshold.csv|각 목적의 Pareto 집합 안에서 최근접 학습 유사도가 기준 이상인 수를 재집계한다. 입력 후보를 바꾸거나 예측 모델을 다시 학습하지 않는다.|
|candidates.csv|기존 후보와 ExtraTrees 또는 평균으로 활성 목적을 바꿨을 때 선택된 CHEMBL5952135를 대조한다. 대안은 사후 비교군이다.|
|ablation.csv|고정 시험 253개와 실제 라이브러리 158,621개의 선별 조건을 각각 단독·공동·공동 및 차이 기준으로 계산한다. TP는 측정 pIC50 ≥ 6이다. 시험 양성 비율은 실제 라이브러리의 유병률로 사용하지 않는다.|
|summary.json|시험 70개 scaffold를 복원추출해 두 모델에 동일한 군을 적용한다. 각 반복은 뽑힌 군의 전체 분자로 RMSE를 계산한다. ExtraTrees − AttentiveFP, seed 42, 10,000회, 양측 percentile 95%다.|
|diversity.csv|새 prior 및 Mol2Mol 실행 각 512회, seed 41·73·103을 비교한다. 평균은 seed별 수치의 단순평균이다. 유효성은 RDKit 파싱 및 원자 존재, 고유성은 canonical isomeric SMILES, connectivity는 nonisomeric SMILES다. 고리 scaffold에서 빈 집합을 제외하고 비고리 분자 수를 별도 표기한다. 중복을 포함한 모든 유효 구조의 자기 쌍 포함 평균 Tanimoto를 1에서 빼 [MOSES IntDiv](https://github.com/molecularsets/moses)의 정의를 구현했다. Morgan radius 2, 1,024 bit, 입체 비포함이다.|
|quality.json, standardized.csv, datasail_neighbors.csv|[ChEMBL Structure Pipeline](https://github.com/chembl/ChEMBL_Structure_Pipeline) 표준화와 모체 변환 전후를 ID로 추적한다. [DataSAIL](https://github.com/kalininalab/DataSAIL)의 run_ecfp로 1,024 bit 유사도를 계산한다. 기존 train/test와 동일 크기의 무작위 분할 100회, seed 42를 비교한다. 이 분석에 DataSAIL의 최적화 분할을 적용하지 않았다. 최초 2,048 bit 기준과 혼합하지 않는다.|

## 추가 계산을 원시 입력에서 다시 실행할 때

- `python -B skill/scripts/experiment/robustness/quality.py`는 CPython 3.12와 보고서 패키지 외에 chembl_structure_pipeline 1.2.4, datasail 1.4.0, cvxpy 1.6.5, importlib_resources 7.1.0, PyYAML 6.0.5, pyarrow 26.0.1, SciPy와 scikit-learn이 있는 별도 환경에서 실행한다. quality.json에 실제 버전을 기록했다.
- `python -B skill/scripts/experiment/robustness/sample.py <Mol2Mol 가중치 경로>`는 [가중치 취득 방법](../../reproduction.md)에 따라 REINVENT4 4.8.24 환경에서 실행한다. prior 모델은 experiment/models/reinvent_pubchem.prior, 입력 모화합물은 generated/seeded/parent.smi이다. CPU 두 스레드, seed와 모델 SHA-256, 원 CSV 해시가 samples의 각 provenance.json에 있다. 이미 완료한 실행을 건너뛰므로 완전 재생성은 별도 작업 복사본에서 samples 디렉터리를 비워 시작한다. 생성 환경과 RDKit 집계 환경을 구분한다.
- 앞선 공식 표본의 prior 2,000회와 Mol2Mol 512회는 변경하지 않는다. 추가 표본 3,072개는 생성 요청 수이며 활성 선별의 분모에 넣지 않는다.
- [모델 재학습](../validation_cv/README.md), [장치별 측정](../benchmark/README.md), [대조군](../docking_controls/README.md)은 독립 실행 경로다. 실측 시간은 기기 부하에 따라 변한다. 저장된 개별 측정값과 예측값의 재집계가 오프라인 검증 대상이다.
