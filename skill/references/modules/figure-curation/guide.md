
# 그림·표 큐레이션

출력 규격은 [`../contracts.md`](../contracts.md)다.

`01`–`03` 모듈 결과, `experiment/manifest.json`, `skill/references/figures.md`를 입력으로 삼는다. 후보 그림마다 답하는 질문, 입력 CSV와 열, 원자료/코드, 입력 해시, 단위·분모·범례를 확인한다. 기존 그림을 모두 싣지 않는다. 핵심은 최종 조합의 trade-off, 동일 held-out 집합의 모델 비교와 후보별 예측 차이, 구조 다양성, 최종 후보 비교 중 이번 근거가 실제로 지지하는 항목만 고른다. 이 AML 프로젝트에 정신질환 또는 환자 개인차 자료가 없으므로 해당 주제를 만들지 않는다. 여기서 개인차는 후보별 모델 예측 차이와 선정 기준 변화에 따른 순위 민감도로 한정한다.

같은 수치·관계를 본문/표/그림에 반복하지 않는다. 최종 후보 구조 패널은 후보 선택이 통과한 뒤에만 사용한다. 수치 수정이나 장식성 그림을 만들지 않는다. 새 그림은 분석 코드와 집계 원자료를 보존하고 manifest 후보를 기록한다.

출력 `04_visual_selection.json`: 선택·제외한 자료의 경로, 질문, 수치 원천, 캡션에 필요한 분모/단위, 중복 사유, 결측 시 blocker. 그림별 경로는 프로젝트 상대경로여야 한다.

## 선택 기준과 전달 계약

1. 필수 과제 질문마다 전달할 결과 한 개를 지정하고 figure/table/text 중 읽기 쉬운 표현을 선택한다. 전체 그림 수는 질문과 지면에 맞춰 조정한다.
2. 각 플롯을 원자료·집계 코드·후보 ID와 대조한다. 예측–실측에는 동일 시험집합, sample n, endpoint 단위와 비교 기준이 필요하다. chemical-space plot에는 표본추출·투영 설정과 범례를 기록한다.
3. 후보 구조 패널은 선택된 canonical isomeric SMILES에서 RDKit으로 만들고 입체·전하·ID를 대조한다. 미확정 후보 패널은 preliminary라고 명시한다.
4. 흐름도는 실제 분기·중복 제거·실패·샘플링을 반영한다. 서로 다른 run의 수를 하나의 직렬 funnel로 연결하지 않는다.
5. 본문·표·그림 사이 같은 수치의 반복을 제거한다. 축·단위·색 범례·한국어 글꼴·색각 접근성·실제 출력 크기 가독성을 확인한다. 모든 차트 위에 한국어 제목이 있는지 확인한다.
6. 제출 차트는 Python·Matplotlib의 객체지향 API로 `skill/scripts/figures.py`에서 생성한다. 입력 CSV·열·전처리·집계·정렬·색상·크기·폰트·DPI·실행 명령·출력 해시는 `skill/references/figures.md`와 sidecar에 기록한다. 재실행 뒤 플롯 데이터와 출력 해시 또는 픽셀 차이 검증 결과를 보존한다.

selected_figures 각 항목은 path, sha256, description, question_id, evidence, code_path, caption_facts, review_status를 담는다. selected_tables는 table_id, question_id, columns, rows_source, evidence, caption_facts를 담는다. caption_facts는 사실 목록이며 제출 캡션 문장은 Solar가 작성한다. 원자료를 찾을 수 없는 그림은 missing_visuals와 blocker로 남긴다.
