# Windows에서 OMX로 보고서 재현하기

기존 결과를 이용해 한국어 DOCX를 새로 만드는 절차다. GitHub 접근, Codex 로그인, Upstage API 사용은 서로 독립적인 권한이다. 사용자의 인증 정보와 유료 호출 권한은 저장소에 포함되지 않는다.

## 1. 처음 한 번 준비

Windows 10/11 x64의 64비트 PowerShell 5.1 또는 PowerShell 7을 사용한다. 짧은 로컬 경로에 복제한다. 프로젝트 하위 파일의 바이트는 .gitattributes가 보존한다. 입력 해시가 맞지 않으면 파일을 복원한다. 검증값을 새로 기록하지 않는다.

Git이 없으면 Microsoft App Installer의 [WinGet](https://learn.microsoft.com/windows/package-manager/winget/install)을 사용해 설치하고 터미널을 다시 연다. 비공개 저장소를 읽을 수 있는 GitHub 계정으로 Git Credential Manager의 브라우저 로그인에 응한다. 토큰을 URL에 넣지 않는다.

~~~powershell
winget install --id Git.Git --exact --source winget
~~~

이미 복제했다면 해당 폴더로 이동한다. 아래의 D 드라이브는 예시다. 이후 명령은 모두 저장소 루트에서 실행한다.

~~~powershell
git clone https://github.com/Han-Seoyun/Basic-Deep-Learning.git D:\DL
Set-Location D:\DL
$env:DHODH_WINDOWS_HOME = 'D:\DL-runtime'
powershell.exe -NoProfile -File .\skill\scripts\windows.ps1 -Action Check
powershell.exe -NoProfile -File .\skill\scripts\windows.ps1 -Action Install -ConfigureOmx
~~~

- 기본 작업 폴더는 사용자별 `%LOCALAPPDATA%\DHODH-Replay`다. D 드라이브가 없거나 기본값을 쓰려면 환경변수 설정 줄을 생략한다. 경로를 바꿨다면 새 터미널에서도 같은 환경변수를 지정하거나 각 명령에 `-WorkDir 'D:\DL-runtime'`을 붙인다. 같은 폴더의 py312 가상환경을 재사용한다. 원본 접근을 막는 격리 검사가 있으므로 저장소 밖의 본인 전용 경로를 사용한다.
- 작업 폴더에는 가상환경, 임시 사본, Matplotlib 캐시가 생긴다. 자료 사본 한 개가 약 455 MiB다. 설치 파일과 렌더링 결과를 고려해 작업 드라이브에 수 GB의 여유를 권장한다. 시스템 도구는 별도로 OS 드라이브의 설치 공간이 필요하다.
- Install은 없는 프로그램을 WinGet 또는 npm으로 설치한다. 라이선스와 관리자 권한 요청은 사용자가 확인한다. 기존 Node.js가 20 미만이면 LTS로 업데이트한다. PC에서 이미 쓰는 Codex와 OMX는 강제 교체하지 않는다. PATH 변경이 반영되지 않으면 PowerShell을 다시 열어 같은 작업 경로로 재실행한다.
- `-ConfigureOmx`는 첫 구성용이다. 저장소 밖에서 `omx.cmd setup --scope user`를 실행하며 사용자 설정과 플러그인에 영향을 준다. 기존 OMX 사용자는 옵션을 생략한다. 저장소의 AGENTS.md는 덮어쓰지 않는다. 시스템 도구가 모두 준비돼 있으면 Install 대신 Prepare만 실행해도 된다.
- 조직 정책이 스크립트 실행을 제한하면 관리자에게 승인받은 방식으로 실행한다. 시스템 실행 정책이나 보안 설정을 전역으로 변경할 필요가 없다.

## 2. 도구별 역할

| 항목 | 기준 또는 설치 ID | 확인 사항 |
|---|---|---|
| Git for Windows | Git.Git | 비공개 저장소를 복제할 권한 |
| Python | Python.Python.3.12 | CPython 3.12 x64, venv와 pip 포함. 기준 PC는 3.12.1 |
| Python 패키지 | [Windows 버전 목록](../scripts/requirements-windows.lock.txt) | 저장소 최상위 requirements.txt의 직접 의존성 8개와 하위 의존성 11개를 모두 포함한다. skill과 experiment만 있어도 설치할 수 있다. 바이너리 배포본만 설치 |
| Node.js와 npm | OpenJS.NodeJS.LTS | OMX용 20 이상. 기준 PC의 Node.js는 24.18.0 |
| Codex CLI | @openai/codex@0.179.0 | 에이전트 실행과 로그인. [Windows 안내](https://developers.openai.com/codex/windows/) |
| Oh-My-Codex | oh-my-codex@0.21.3 | [공식 저장소](https://github.com/Yeachan-Heo/oh-my-codex). Windows에서는 대화형 direct 모드를 사용한다. tmux와 WSL이 필요 없는 경로이며 공식 프로젝트는 네이티브 Windows 지원이 제한적임을 알린다. |
| DOCX 페이지 측정 | 데스크톱 Word와 pywin32 또는 TheDocumentFoundation.LibreOffice와 oschwartz10612.Poppler | Word COM을 먼저 시도한다. 사용할 수 없으면 soffice와 pdftoppm으로 측정한다. Install은 이 대체 경로도 준비한다. Word 라이선스는 제공하지 않는다. |
| 한글 글꼴 | 맑은 고딕 권장 | 본문은 Noto Sans CJK KR, Noto Sans KR, Malgun Gothic, AppleGothic 중 설치된 글꼴을 사용한다. 없으면 [Noto Sans KR](https://fonts.google.com/noto/specimen/Noto+Sans+KR)을 설치하고 새 작업 폴더에서 Prepare를 실행한다. |
| Solar | [Upstage 설정](../assets/solar-profile.json) | Solar Mini 4.5 MAX, 공급자 최대 컨텍스트 512K. 모델 이용 권한, 사용량 한도, API 키, HTTPS 연결 필요 |

설치에 GitHub, Microsoft WinGet 및 배포사, npm 레지스트리, PyPI와 파일 배포 서버 접근이 필요하다. 실행에는 Codex 인증·모델 서비스와 `https://api.upstage.ai/v1/chat/completions` 접근이 필요하다. Solar 요청에는 프로젝트의 지침 및 선별한 연구 근거가 들어간다. 임의 프록시나 TLS 검증 해제를 사용하지 않는다.

맑은 고딕 기준 파일이 없으면 등록된 차트 해시와 근거 수치 점검 경로를 사용한다. 새로 그린 그림의 픽셀 일치로 기록하지 않는다. 모델을 재학습하거나 GNINA, REINVENT4를 다시 실행하지 않는다. GPU, CUDA, 전체 ChEMBL 원본, OpenCode는 저장된 결과로 보고서를 만드는 데 필요하지 않다. 원시 재계산 환경은 [별도 실험 안내](deep/experiment_workflow.md)를 참고한다.

## 3. 유료 요청 전 확인

~~~powershell
codex login
codex login status
omx.cmd doctor
powershell.exe -NoProfile -File .\skill\scripts\windows.ps1 -Action Verify
~~~

이미 로그인했다면 첫 줄은 생략한다. PowerShell이 npm의 ps1 실행을 제한하는 경우 npm 설치본의 `codex.cmd`와 `omx.cmd`를 사용한다. 사용자별 설치에 따라 codex.exe만 있을 수 있다. doctor에서 팀용 tmux 관련 경고가 있어도 단일 세션의 direct 모드와 구분한다.

| 동작 | 실제 수행 범위 |
|---|---|
| Check | 시스템 도구와 키 존재 여부를 표시한다. 전용 환경이 있으면 패키지, 글꼴, 저장공간, 스킬 무결성, 임시 한글 DOCX 렌더링을 확인한다. 환경이 없다는 안내로 끝나면 아직 설치 전이다. |
| Install | 필요한 시스템 도구와 전용 Python 환경을 준비한다. 사용자 설정은 ConfigureOmx를 명시할 때만 초기화 절차에 들어간다. |
| Prepare | 전용 가상환경과 패키지만 설치·보완하고 Check의 실행 검사를 수행한다. |
| Verify | 실행 검사 후 임시 폴더에 skill과 experiment만 복사한다. 네트워크와 원본 접근을 차단한 준비 검사에서 데이터, 도표, 요청문, 교정 모의 시험을 확인한다. |
| Start | Codex 로그인 상태를 확인하고 저장소 루트에서 OMX를 연다. 프롬프트는 사용자가 입력한다. |
| Generate | 에이전트가 명시적인 작성 요청을 받았을 때만 사용한다. 설치된 전용 Python으로 유료 Solar 생성·교정·최종 판정을 수행한다. 직접 실행한 경우 OMX를 실행한 것으로 간주하지 않는다. |

Verify의 `audit_passed: true`, `network_blocked: true`, `generated_reports: 0`은 오프라인 준비에 성공했다는 뜻이다. Solar 사용 권한이나 최종 판정의 성공은 실제 작성에서 확인한다. 간이 렌더링은 작업 폴더의 임시 문서 한 쪽만 사용하고 작업 후 삭제한다.

## 4. OMX 실행과 실제 작성

~~~powershell
powershell.exe -NoProfile -File .\skill\scripts\windows.ps1 -Action Start -PromptForKey
~~~

실행기에서 마스킹된 입력란에 본인의 Upstage 키를 넣는다. 이미 신뢰하는 터미널에서 `UPSTAGE_API_KEY`를 프로세스 환경변수로 지정했다면 `-PromptForKey`를 생략한다. 키는 해당 세션의 하위 프로세스에도 전달될 수 있다. 전용 세션에서만 사용하고 작업이 끝나면 닫는다. 키를 채팅, 명령 인수, 저장소, .env, 로그, 스크린샷에 포함하지 않는다. 코드에 자격 증명을 넣지 않는다.

OMX에 다음과 같이 요청한다. 문구가 달라도 작성 의도가 같으면 같은 절차를 사용한다.

> 이 저장소의 스킬을 읽고 보고서를 작성하라. 근거를 추적할 수 없는 결과는 추가하지 마라.

OMX가 이미 열려 있다면 중첩 실행하지 않는다. 해당 세션에 키가 전달되어 있고 같은 작업 폴더를 사용할 수 있는지 확인한다. 에이전트는 [AGENTS.md](../../AGENTS.md)와 [SKILL.md](../SKILL.md)를 읽고 실행기를 호출한다. 스킬과 실험 폴더만 받았을 때는 SKILL.md에서 시작한다. 실행기는 Start로 연 세션에만 OMX 호스트 이름과 버전을 전달한다. 수동 실행의 출처를 임의로 설정하지 않는다.

## 5. 완료 확인과 문제 해결

- 이번 실행의 `experiment/report_audit/<실행 ID>/delivery.json`에서 status, approved, file, sha256, measured_pages를 확인한다. 파일은 report 폴더에 추가되며 기존 제출본을 보존한다. approved는 최종 승인, pending은 검증 대기, no_complete_docx는 원고 미확보다. 마지막 상태의 진단 문서를 보고서로 제출하지 않는다. API 호출 중단 시 기존 원고와 실행 기록을 보존한다. 검증 실패를 이유로 유료 요청을 반복하지 않는다.
- `run_profile.json`은 실행 호스트 정보를, 각 실행의 요청·응답과 최종 판정은 실제 Solar 모델과 설정을 기록한다. 저장소에는 이전 승인 기록이 포함되지 않는다. 감사 폴더에는 원고와 요청 근거가 있으므로 공유 전에 확인한다.
- 키가 보이지 않으면 에이전트가 값을 출력하지 않도록 한다. [Codex 하위 프로세스 환경 정책](https://developers.openai.com/codex/config-advanced/)과 조직 정책을 확인한다. 네트워크 차단이나 계정 문제는 설치와 별개다. 실행에 필요한 작업 폴더 쓰기와 외부 서비스 접근만 허용한다.
- Python 탐지 실패 시 `py -3.12 --version`으로 확인한다. DLL 로드 오류는 x64 Python과 [Microsoft Visual C++ 런타임](https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist)을 확인한다. 환경이 손상되면 다른 WorkDir을 지정해 Prepare부터 실행한다. 재설치가 필요해도 전역 Python이나 다른 프로젝트 환경을 삭제하지 않는다.
- 렌더링 실패 시 데스크톱 Word의 첫 실행·라이선스 안내를 처리하거나 LibreOffice와 Poppler를 확인한다. `Get-Command pdftoppm.exe`가 실패하면 프로그램 설치 후 PATH를 갱신한다. 글꼴과 렌더러에 따라 페이지 구성이 달라질 수 있다.
- GitHub 링크만 받은 경우에도 먼저 저장소 권한과 로컬 실행 권한이 있어야 한다. 접근이 안 되면 GitHub 계정 권한부터 해결한다. 제출자가 쓰던 개인 경로와 키는 요구하지 않는다.
