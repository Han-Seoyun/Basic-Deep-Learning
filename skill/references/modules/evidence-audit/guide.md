
# 근거 감사

출력 규격은 [`../contracts.md`](../contracts.md)다.

프로젝트 루트에서 `experiment/manifest.json`을 읽고 각 경로가 루트 내부에 존재하며 SHA-256이 일치하는지 검사한다. 입력 행·성공/실패·고유 구조·부모 분자·상태·포즈를 서로 다른 분모로 비교한다. 원자료, 요약, README, 로그가 충돌하면 수정하지 말고 최신 실행의 검증 파일과 실행 시각을 대조해 blocker로 기록한다.

최종 보고서 필수 역할은 `admet_summary`, `target`, `docking`, `selection`, `candidates`, `figure`다. 파일 이름만 있는 경우는 충족으로 세지 않는다. 최신 GNINA 결과가 manifest에 빠져 있거나 요약 상태가 도킹 전으로 남아 있으면 역할·상태 충돌을 각각 적는다. 빈 placeholder, 오래된 preflight, 체크포인트만으로 실행 완료를 주장하지 않는다.

출력은 `contracts.md` 형식의 `01_evidence_audit.json`. 파일 해시/경로 오류, 수치 충돌, 필수 역할 누락은 `gate_final_report=false`, `status=blocked`로 설정한다. 해결 방법을 제안할 수 있지만 원자료나 manifest를 이 단계에서 고치지 않는다.

## 감사 범위와 판정

1. 보존된 manifest의 파일·해시·역할과 후속 산출물의 run_id, 입력 구조 집합, 실행 명령을 대조한다. mtime만으로 최신 근거를 선택하지 않는다.
2. 값의 단위를 input row, canonical structure, scaffold, parent, state, pose로 명시하고 각 단계에서 입력 = 통과 + 제외 + 실패 + 미처리를 대조한다. 분기·중복 제거가 있으면 ID 집합의 교집합과 합집합을 확인한다.
3. 전체 재계산, 보존 요약 대조, 행별 ID 점검 중 실제 수행한 검증 수준을 적는다. 자동 audit의 count_checks는 저장 요약 대조이므로 실제 CSV 전량 검증 범위를 추가 기록한다.
4. 오래된 요약과 후속 도킹 결과의 충돌을 원본 경로와 key로 기록한다. 해결은 근거 생산 단계의 요약 갱신과 manifest 재등록 후 새 run에서 확인한다.
5. 구조 유효성, 재도킹 기준, 모델 split 누출 등 과학 검수는 담당 모듈의 확인 결과를 수집한다. 감사의 pass는 등록된 범위에만 적용한다.

blocker는 code, affected_paths, reason, recovery, owner를 담는다. 복구 가능한 누락은 담당 모듈로 되돌리고, 입력 hash가 바뀌면 새 run을 시작한다. hash 오류가 있는 자료를 사용한 전문 단계의 pass는 취소한다.
