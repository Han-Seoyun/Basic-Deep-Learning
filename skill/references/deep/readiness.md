# DHODH evidence status · 2026-12-15

Use the expanded run for the primary selection table. Historical PAINS-filtered counts below refer only to the initial sample. Use the separate seeded generation summary for post-selection exploration. Of 512 Mol2Mol outputs, 497 parsed successfully. Removing 13 exact parent copies and 222 repeated nonparent structures left 262 distinct analogues covering 104 nonempty Murcko scaffolds. Do not count these as screened leads. The reported 104 analogues sharing the parent's scaffold is a separate count with a different unit.

Use the run-specific handoff and chart index. The initial 100-compound allocation and expanded GNINA run are separate cohorts. The latter covered 3,879 states from 2,509 parents. Six invalid states were removed, leaving 3,873 states and 2,507 parents. One representative pose per retained parent was checked. Of these, 2,208 passed the 22 specified checks. Earlier progress counters are historical.

The six-objective Pareto set contains 433 parent compounds. Only CHEMBL4931814 also meets the two heuristic similarity and agreement criteria. Its similarity is close to the cutoff. Pose checks do not validate binding, selectivity or cellular activity. Redocking results describe the reference ligand only.

Select registered panels according to the research questions. Only in the initial pilot, ChemBERTa covered 1,947 valid structures and AttentiveFP covered 318. In the expanded screen, 322 generated structures passed the filters and 4 passed the two-model gate. Explain how CPU training of the small graph ensemble, a frozen encoder, one Chemprop seed and subset docking limited cost.

## 초기 선별 단계 기록 — 확대 선별 표에 인용하지 않음

완료:
- DHODH/MEN1/KDM1A/ENPP1/WEE1의 활성 데이터 정제·구조 적합성 비교. 인간 DHODH–AML을 선정. target_decision.md, target_comparison.csv, target.json 참조.
- 기존 ChEMBL 입력 2,897,819행의 ADMET 결과 전량 집계: 성공 2,897,804, 실패 15. 물성/PAINS/용해도/AMES/hERG/DILI 기준 통과 164,779행.
- 통과 행의 seed 고정 30,000행 표본 중 중복·다성분을 제외한 28,289개 구조(13,568개 골격)에 실제 DGL-LifeSci AttentiveFP 3 seed 추론.
- DHODH 정제 1,649개 구조의 scaffold split: train 1,179 / validation 217 / test 253. AttentiveFP 및 ECFP ExtraTrees 학습·평가·가중치 저장. 시험 RMSE는 각각 약 1.05, 0.97 pIC50. 결과를 모델의 우열 과장 없이 제시.
- REINVENT4에서 2,000개 생성: 유효 고유 구조 1,947, 골격 1,576. 제공 ChEMBL의 성공 canonical 목록과 일치하지 않는 1,943개. RL/fine-tuning은 수행하지 않음.
- 생성분자 1,947개에 공식 ADMET-AI 예측 완료(실패 0), 기존 계산과 가중치 해시 동일. 같은 필터를 통과한 318개(194개 골격)에 GNN 추론.
- 서로 다른 100개 골격의 도킹 우선순위 및 3D 입력 상태 conformer. ChEMBL 근접군 60 / ChEMBL 탐색군 20 / 생성 탐색군 20. 전자는 최근접 학습 Morgan Tanimoto >=0.4를 사용한 휴리스틱이며 검증된 applicability domain이 아님.
- 당시 그림 6개는 초기 자료다. 이번 출력에는 현행 manifest에 등록된 그림만 선별해 사용한다.

## 해석 제한과 향후 제출 단계
- GNINA 출력이 존재해도 수용체/리간드 상태, 포즈 적합성, 실행 집합, 최종 통합 후보 선정이 검증됐다는 뜻은 아니다. 도킹 우선순위와 실험 후보를 구분한다.
- Solar Mini 4.5 API 키 설정 후 보고서 작성·DOCX 시각검사.
- GitHub 원격 업로드와 전체 ADMET CSV 외부 배포 위치 확정.

재현 실행 절차는 experiment_workflow.md를 따른다. 원래 Windows ADMET 기록은 과거 provenance로 보존했으며 이번에 전체 CSV의 모든 입력 ID를 원본과 행별 재대조하지는 않았다. 전량 집계 및 입력 파일 SHA-256은 이번 작업에서 계산했다.

이 문서의 초기 실행 수치와 완료 목록은 연구 이력이다. 현행 보고서의 모집단·후보·도킹·유사체 수치는 `experiment/reproduction.json`으로 고정된 확대 선별 및 후속 평가 자료와 실행별 handoff를 우선한다. 상위 폴더나 과거 작업 디렉터리는 제출 재현 입력이 아니다.
