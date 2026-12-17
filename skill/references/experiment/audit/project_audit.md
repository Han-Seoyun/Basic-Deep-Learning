# 프로젝트 감사: 초기 증거 목록

상태: 역사 기록. 아래의 “현재”, “누락”, “진행 중”은 모두 2026-12-13 당시 판단이며 현행 제출 상태가 아니다. 보고서 재현과 최종 판단은 `skill/SKILL.md`, `experiment/reproduction.json`, 실행별 handoff를 우선한다. 이 문서를 Solar 근거 또는 현재 작업 목록으로 사용하지 않는다.

## 구조와 보존
당시 `experiment/`의 API 스냅샷, 학습·생성·ADMET·스크리닝·GNINA 결과와 외부 `predock_20261123/` 작업 폴더를 조사했다. 이후 제출 구조와 재현 하네스가 완성됐으므로 당시의 `skill/`, `report/`, Git 상태 설명은 폐기된 상태 정보다.

## 데이터와 모델
- ChEMBL37의 인간 DHODH 생화학적 활성 정제 데이터와 5개 표적 비교 자료: `training/*_curated.csv`, `raw/`, `target_comparison.csv`. 정확한 쿼리·분할 재현은 추가 검토 필요.
- AttentiveFP GNN 3 seed(17,29,43): 분자 그래프에서 pIC50 예측. `models/attentivefp_seed*.pt`, `training/metrics.json`. 버전은 실행 환경 기록과 별도 대조 필요.
- Morgan ECFP + ExtraTrees: 분자 지문에서 pIC50 예측; `models/ecfp_extratrees.joblib`.
- ADMET-AI 2.0.1: SMILES에서 ADMET·물성 예측. `admet/run_metadata.json`, 원본 `admet_ai_inference/full_results/`.
- REINVENT: 분자 생성; `generated/reinvent_raw.csv`, `generated/diversity_summary.json`, `models/reinvent_pubchem.prior`. 버전과 정확한 모델 구성 추가 검토 필요.
- GNINA 1.3.3: 3D 단백질과 리간드에서 결합 포즈 및 점수 예측. `gnina_screen/all_verified_states.sdf`, 로그 및 `final_validation.json`.

## 전처리 및 결과
기록상 scaffold-disjoint 분할 하나, seed 3개 앙상블이다. 테스트 253개에서 GNN RMSE 1.0496, R² 0.2053; ECFP ExtraTrees RMSE 0.9734, R² 0.3165 (`training/metrics.json`). 서로 독립적인 여러 분할의 반복 검증은 아니다.
REINVENT 2,000개 출력 중 유효·고유 1,947개, 이 중 1,943개가 성공적으로 ADMET 처리된 ChEMBL37 구조와 정확한 canonical isomeric SMILES로 일치하지 않았다. 이는 특허·전체 데이터베이스 기준 신규성 증명이 아니다 (`generated/diversity_summary.json`).
GNINA 입력 3,879 상태, 2,509 부모, 출력 34,911 포즈, 상태별 9개 및 누락 0개로 기록됨. B5O top-1 RMSD 0.9159, 0.6008, 0.8807 Å. 입력 상태는 pH 7.4, 대표 tautomer 및 최대 2개 상태의 제한이 있다. 결과 ID와 포즈 수의 완전성은 화학적 타당성이나 점수의 유효성을 보장하지 않는다. GNINA 보조인자 원자형·전하, 상태별 구조 정합, 최종 리간드 자세 및 활성/비활성 대조군 검증은 추가 확인 필요.

## 누락·불완전
다중 표적 비교는 있으나 현재 보이는 도킹은 DHODH 단일 표적. Pareto frontier, 별도 도킹 엔진, 후보별 구조 상호작용 평가, 대조군 기반 도킹 enrichment, 보정된 예측 불확실성, 대시보드, 역합성 및 Solar Pro 4 최종 보고서는 확인되지 않았다. 초기 100개 도킹에는 RDKit 산소 원자가 오류가 기록되었다. 기존 `target.json`과 `results_summary.json`의 도킹 미완료 문구는 후속 결과보다 오래된 상태이며 수정하지 않았다.

## 재현성과 자원
실제 가상환경 `.venv-gnn`에는 macOS 경로가 남아 이 Windows 시스템에서 이식성이 없다. Windows ADMET Python 및 Docker GNINA 환경의 사용 기록은 있으나, 학습 소스·버전·무결성 및 전체 재실행은 검증되지 않았다. GNINA에는 GPU RTX 4060 8GB와 Docker/WSL이 사용되었고, 입력·출력 SDF 보존과 디스크 공간이 필요하다. 신규 실험별 시간·메모리는 벤치마크 전 미확정.

## 표적 확인
[RCSB 6J3B](https://www.rcsb.org/structure/6J3B): 인간 DHODH, E. coli 발현, 기재된 변이 없음, X선 1.60 Å, R-free 0.176, 공결정 inhibitor 1289. [Sykes 등](https://pubmed.ncbi.nlm.nih.gov/27641501/)은 전임상 AML 모델에서 DHODH 억제와 분화 장애 완화의 연관성을 보고했다. 결합 위치의 원문 확인, 다른 4개 표적의 질환별 원자료 및 임상 근거 대조는 남아 있다.

## 2026-12-13 Phase 1 추가 직접 감사
`phase1_integrity.py`를 Windows ADMET 환경에서 실행한 결과를 `phase1_integrity.json`에 보관했다. DHODH split 1,649행은 train 1,179·validation 217·test 253이고, CSV에 기록된 scaffold, canonical SMILES, ChEMBL ID의 각 분할 간 중복은 0이다. 이는 데이터 원천 누출이나 유사 scaffold 간 누출이 없다는 증명은 아니다.
GNINA SDF 34,911개 레코드는 비정제 파싱 가능하고 3,879 상태 모두 9 포즈와 필수 세 점수를 갖는다. 그러나 RDKit sanitization에서 6개 상태의 54개 포즈가 실패했다. 상태 ID는 JSON을 참조하며 원인을 검토하기 전 후보에서 제외해야 한다. 기존 `parent_scores.csv`는 sanitize=False로 만들어져 이를 반영하지 않는다. 포즈 수 완전성은 화학 구조 유효성과 다르다.
당시에는 `skill/`과 보고서 재생성 스크립트를 확인하지 못했다. 이 진술은 현행 제출본에 적용되지 않는다. 과거 `.venv-gnn`과 오래된 README 상태는 provenance로만 남기며, 현재 에이전트는 최상위 `AGENTS.md`와 `skill/SKILL.md`에서 시작한다.
GPU RTX 4060 8,188 MiB, Docker Linux 서버 29.9.3을 확인했다. 주요 모델과 입력/출력 SHA-256은 phase1_integrity.json에 기록했다. 이 감사는 파일 전부의 의미론적 검토 및 공식 데이터베이스 교차 검증을 완료한 것이 아니다.
