# 후속 분석 자료 안내

최종 선별 재현은 [제출 스킬](../../../SKILL.md)을 따른다. 이 폴더의 개별 연구 스크립트는 원 계산을 기록한 자료다. 보고서용 집계에는 저장된 CSV와 JSON을 사용한다.

| 분석 질문 | 결과 | 해석 범위 |
|---|---|---|
| 같은 시험집합에서 어떤 모델의 오차가 작은가 | test_similarity_error_diagnostics.csv, baseline_metrics.json, chemberta_metrics.json, chemprop_metrics.json | scaffold 시험집합 253건. 외부 검증과 구분 |
| 모델 간 후보 예측이 얼마나 다른가 | candidate_three_models.csv, candidate_uncertainty.csv | 예측 범위와 seed 표준편차는 보정된 신뢰구간이 아님 |
| 어떤 목적함수 조합이 선택을 바꾸는가 | pareto_scenarios.csv, pareto_scenarios.json | 2,507개 모물질에 같은 조건을 적용한 네 시나리오 |
| 대표 포즈의 검증 범위는 어디까지인가 | posebusters_representatives.csv | 22개 항목을 모두 통과한 대표 상태 2,208건. ProLIF top5는 별도 탐색 |
| 생성 공간은 어떻게 달라졌는가 | chemical_space_metrics.json, reinvent_chemberta_inference.json | 기존 prior 결과. 선별 후 유사체는 ../generated/seeded/summary.json 참조 |

[실행 환경](ENVIRONMENT.md)과 대형 패키지는 분리했다. chemberta_model과 chemprop_run에는 실제 계산 당시의 모델과 분할 정보가 들어 있다. 정리 이전의 실행 로그·상태 기록보다 위 결과와 [재계산 요약](../../../../experiment/expanded_screen/outputs/replay_summary.json)을 우선한다.
