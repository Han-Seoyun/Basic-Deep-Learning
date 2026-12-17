# 하네스 모듈 간 산출물 계약

각 모듈은 `report/orchestration/<run_id>/`에 UTF-8 JSON을 기록한다. 모든 결과는 `{ "schema_version": 1, "skill": "...", "run_id": "현재 실행 ID", "status": "...", "created_at": "ISO-8601 UTC", "inputs": [{"path":"프로젝트 상대 경로", "sha256":"..."}], "findings": [], "limitations": [], "blockers": [] }`의 공통 필드를 포함한다. 다른 실행의 JSON 재사용을 막기 위해 `run_id`는 파일 위치와 일치해야 한다. 모든 정량 finding은 `claim`, `value`, `unit`, `denominator`, `evidence`(경로와 행/ID/JSON key)를 포함한다. 출처가 없으면 `evidence: []`와 blocker를 쓴다.

| 산출물 | 추가 필드 | 허용 상태 |
|---|---|---|
| `01_evidence_audit.json` | `gate_final_report`, `manifest_hash`, `missing_roles`, `hash_mismatches`, `stale_conflicts`, `count_checks` | `pass`, `blocked` |
| `02_target_model.json` | `target_rationale`, `model_roles`, `evaluation`, `selection_flow`, `candidate_readiness`, `claim_evidence` | `pass`, `blocked` |
| `03_molecular_diversity.json` | `libraries`, `valid_unique_scaffold_counts`, `novelty_comparisons`, `evaluation_reach`, `claim_limits` | `pass`, `blocked` |
| `04_visual_selection.json` | `selected_figures`, `selected_tables`, `excluded_duplicates`, `missing_visuals` | `pass`, `blocked` |
| `05_report_handoff.json` | `report_status`, `required_questions`(과제 4항목의 answered/evidence), `approved_evidence`(path/hash), `figure_paths`, `citation_urls`, `section_budget` | `progress_only`, `ready_for_solar`, `blocked` |


`report_status=ready_for_solar`만 API 생성을 허용한다. 키 없는 항목, 미검증 후보, manifest 밖 그림, 입력 해시 변동은 pass로 격상하지 않는다. 숫자를 보정·추정해 맞추지 말고 충돌을 blocker로 보존한다.


## 구조와 의존성

모든 evidence 참조는 path와 locator(JSON key, CSV의 ID 또는 행 식별자)를 담는다. 값이 미측정이면 null과 사유를 저장한다. inputs에는 실제 읽은 원자료 및 선행 모듈 JSON의 SHA-256을 넣는다. 상대 경로 기준은 항상 프로젝트 루트다.

- target_rationale, candidate_readiness, evaluation은 객체다. model_roles, selection_flow, claim_evidence는 배열이다.
- libraries, valid_unique_scaffold_counts, novelty_comparisons, evaluation_reach, claim_limits는 배열이다.
- selected_figures, selected_tables, excluded_duplicates, missing_visuals는 배열이다.
- required_questions와 section_budget는 객체다. approved_evidence, figure_paths, citation_urls는 배열이다.
- 전문 단계의 pass는 해당 검토 완료를 뜻한다. 최종 후보 준비 여부는 candidate_readiness.status로 따로 기록한다. 최종 후보가 pending이면 final 생성은 차단한다.

논문형 한국어 본문과 등록 그림 및 표로 구성한다. 각 필수 질문의 근거와 판단을 본문에서 검토한다. 분량은 연구 주제에 따라 정한다. 과제 필수 조건은 본문 11pt와 최종 문서 20쪽 이하이며, 20쪽을 분량 목표로 삼지 않는다.

## 이번 실행의 상태

준비 기록 state.json의 stages는 각 단계 인계 결과를 유지한다. report_generation은 ready_for_solar, solar_generated_needs_review, rendered_needs_measurement_review 순으로 진행한다. 교정 시 다시 조판과 측정을 거친다. 초기 감사 blocked 및 progress_only에서는 제출 원고를 생성하지 않는다.

보관된 state.json의 최종 status와 report_generation은 같은 감사 폴더 delivery.json의 상태를 반영한다. approved는 모든 자동 검사와 Solar 최종 승인이 완료된 파일, pending은 보존된 검증 대기 파일, no_complete_docx는 완결 파일을 얻지 못한 경우다. 파일이 있으면 file과 sha256을 확인한다. 실패 시 reason을 읽는다. visual_review_completed는 실제 이미지 육안 검사가 없으므로 false다. 과거 reviewed 표기는 제출 승인 근거로 쓰지 않는다.
