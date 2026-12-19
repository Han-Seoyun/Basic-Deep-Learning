# 원고 인계와 최종 판정

[최상위 지침](../../../SKILL.md)의 실행 순서와 교정 예산을 따른다. 다른 프로젝트의 문서, 이전 제출본, 특정 실행 ID는 사용하지 않는다.

## 작성 전

`05_report_handoff.json`의 required_questions에는 target_rationale, model_selection, candidate_structure, expanded_search의 answered와 evidence가 있어야 한다. approved_evidence는 경로와 해시, figure_paths는 선택한 그림, citation_urls는 등록된 출처와 일치해야 한다. section_budget은 본문 11pt, 최대 20쪽과 편집 목표를 기록한다. 준비 상태는 승인과 구분한다.

## 검증 순서

1. [자동 검사](../../../scripts/deep/submission_checks.py)의 audit은 표·본문 수치와 계산 조건의 일치, 도표 배치 및 핵심 결론을 확인한다. 전체 진단용 diagnostic_audit은 생성·승인·재시도에 사용하지 않는다. 인용과 글쓰기 지침은 초안에 전달하며 문체나 인용 순서 때문에 교정을 반복하지 않는다.
2. [Solar 검토](../../../scripts/deep/semantic_gate.py)는 numbers, placement, conclusion 세 항목만 판정한다. 최초 선별과 [사후 연구](../../experiment/post_selection.md)의 조건을 지키고, 완료한 계산과 미수행 실측을 구분한다. 구체적 오류가 있는 필드만 Solar가 고친다. 원응답과 교정 이력의 해시를 확인한다.
3. [조판 규칙](../../deep/guide.md)에 따라 제목과 개요부터 배치한다. 첫 그림 폭은 171mm다. 필요하면 166mm, 158mm와 표 행 묶음 조건을 시험한다. 본문 크기와 여백은 유지한다. 작은 표는 통째로 묶고 긴 표는 머리글을 반복한다. 마지막 행과 캡션을 함께 둔다.
4. [페이지 측정](../../../scripts/review_layout.py)은 그림·캡션·해석 위치, 표 행, 참고문헌 시작 쪽과 여백을 검사한다. 마지막 쪽을 제외한 하단 공백 35% 초과는 검토 권고, 60% 초과는 재배치 기준이다. 측정 결과와 미리보기 해시는 page_review.json에 남긴다. 자동 측정은 이미지 육안 검토로 표시하지 않는다.
5. [최종 판정](../../../scripts/run_submission.py)은 같은 실행의 과학 판정, 실제 DOCX 해시, 전 페이지 측정, 개요와 결론을 대조한다. 최종 응답에는 approve, conclusion_ok, reviewed_pages, issues, rationale가 필요하다. 판정 누락과 실질적 오류를 구분하고 같은 실행에서 복구한다. 최종 상태는 [산출물 계약](../contracts.md)을 따른다.
