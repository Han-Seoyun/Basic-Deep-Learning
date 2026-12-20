# 딥러닝 기말 프로젝트

작업을 시작하기 전에 [skill/SKILL.md](skill/SKILL.md)를 먼저 읽는다. Oh-My-Codex(OMX)와 범용 에이전트 모두 이 저장소의 루트에서 작업한다. 보고서 작성 규칙과 판정 기준은 해당 스킬을 따른다.

- Windows에서는 [설치·점검 안내](skill/references/windows-omx.md)와 [실행 스크립트](skill/scripts/windows.ps1)를 따른다. 첫 실행은 Check로 확인한다. 필요한 경우 Prepare로 전용 Python 환경을 준비한다. 설치·점검만 요청받으면 Generate를 실행하지 않는다. 이미 OMX 안에서 실행 중이면 Start로 중첩 실행하지 않는다.
- 사용자가 보고서 작성 또는 재현을 요청하면 [재현 모듈](skill/scripts/reproduce.py)의 생성 기능을 사용한다. 열람·점검·준비 요청에는 유료 호출이나 원고 생성을 하지 않는다.
- 연구 근거는 현재 저장소의 skill과 experiment에서만 가져온다. 기존 report, 과거 실행 기록, 상위 경로를 입력으로 사용하지 않는다. 추적할 수 없는 결과를 추가하지 않는다.
- 원고 작성·교정·과학 검토·최종 판정은 [고정 설정](skill/assets/solar-profile.json)의 Upstage Solar Mini 4.5 MAX가 담당한다. 호스트는 실행과 결과 전달만 담당한다. 인증 정보는 실행 환경에서만 읽는다.
- 입력 해시를 임의로 갱신하지 않는다. 기존 보고서를 보존하고 이번 실행의 delivery.json에 기록된 승인 여부와 산출물 경로를 확인해 전달한다. 오류가 남아도 이번 실행의 검증 대기 원고나 부분 원고를 전달한다. 복구할 원고가 없으면 오류 기록 DOCX를 구분해 전달한다.
