
# 표적·모델 해석

출력 규격은 [`../contracts.md`](../contracts.md)다.

먼저 `01_evidence_audit.json`을 확인한다. 근거 경로/해시가 감사되지 않았으면 수치를 확정하지 않는다. `experiment/target.json`, `target_decision.md`, `target_comparison.csv`, 원문헌 URL을 검토해 질병–표적–작용 방향–PDB 선택 사슬과 한계를 정리한다. 링크 근거는 가능한 경우 1차 출처에서 확인한다.

각 모델에 대해 입력, 실제 수행 범위, 학습/검증/시험 분리, 기준 모델과 비교 공정성, 지표, 자원·실패, 선별 결정에 사용된 출력을 연결한다. endpoint 여러 개를 독립 모델 여러 개로 세지 않는다. 분자 행·구조 수·scaffold 수의 분모를 보존한다. 예측 활성과 AML 세포 효능은 구분한다. `candidate_readiness`가 확정되지 않으면 최종 후보를 선언하지 않는다.

출력 `02_target_model.json`에는 각 주장을 근거 파일 및 레코드/JSON key로 연결한다. 결론보다 불일치와 평가 한계를 먼저 보존한다.

## 전문 검토 절차

1. 질병 하위유형, species, gene/UniProt/ChEMBL ID, 작용 방향, PDB chain·변이·ligand·cofactor를 연결한다. 문헌 근거의 주장 범위와 실제 계산 endpoint를 구분해 기록한다.
2. 모델마다 version/weights, 입력 표현, 학습 endpoint와 단위, split ID, 사용 seed, validation 선택, test 표본, 계산 자원·시간, 실패 처리, 실제 후보 선별에서 바꾼 결정을 정리한다. ChemBERTa encoder와 학습 head, RDKit descriptor와 예측 모델을 각각 설명한다.
3. 모델 비교는 동일 시험 구조·endpoint·전처리인지 확인한다. scaffold split의 누출, assay pooling, nearest-train similarity, seed 간 불일치와 검증된 uncertainty를 구분한다. 기준 모델이 더 좋으면 그 결과를 유지한다.
4. 원래 100개 우선순위와 확대 GNINA 실행을 별도 run으로 추적한다. parent→state→pose 집계 규칙, affinity/CNNscore/CNNaffinity의 단위와 방향, redocking RMSD 정의·seed·기준, invalid state 제외·실패 수를 확인한다.
5. 후보는 ADMET·물성·활성 예측·도킹·구조 검토의 trade-off로 선택한다. 사후 변경한 임계값·할당량과 근거를 남긴다. 모든 평가 항목의 결측 처리 및 구조 유효성 확인 후에만 candidate_readiness.status=selected로 둔다.

candidate_readiness는 status(selected 또는 pending), evidence, candidates를 갖는다. candidates 각 항목은 id, canonical_isomeric_smiles, scaffold, source_library, source_run, prediction_records, docking_state_id, selection_reason, limitations를 담는다. prediction_records는 metric/value/unit/direction/evidence를 포함한다. claim_evidence는 claim_id, claim, evidence, scope, limitations를 연결한다. 준비가 덜 된 후보는 pending으로 기록한다.
