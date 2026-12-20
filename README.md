# 인간 DHODH 표적 가상 스크리닝을 통한 급성 골수성 백혈병 치료 후보물질 선별

[제출 보고서](report/딥러닝_최종보고서_20251261한서윤.docx) · [재현 스킬](skill/SKILL.md) · [실험 근거](experiment/) · [Windows 설치와 문제 해결](skill/references/windows-omx.md)

[기본 Python 패키지](requirements.txt)는 저장소 최상위에 있다. 기존 Python 3.12 가상환경에서는 `python -m pip install -r requirements.txt`로 설치한다. Windows 자동 설치는 [독립 설치 목록](skill/scripts/requirements-windows.lock.txt)에 고정된 기본 패키지와 하위 의존성을 함께 설치하므로 두 방법을 모두 실행할 필요가 없다.

## Windows에서 처음 실행하기

기존 보고서를 입력에서 제외하고 `skill`과 `experiment`로 한국어 DOCX를 새로 만든다. Oh-My-Codex(OMX)가 실행을 맡고 Upstage Solar Mini 4.5 MAX가 작성·교정·최종 판정을 맡는다. GPU나 모델 재학습은 필요하지 않다.

**사전 준비** 64비트 Windows PowerShell, Git과 비공개 저장소 접근 권한, WinGet, Codex 로그인 수단, 본인의 Upstage API 키와 사용 한도가 필요하다. 처음 두 줄은 이미 복제한 경우 생략하고 저장소 루트로 이동한다.

~~~powershell
git clone https://github.com/Han-Seoyun/Basic-Deep-Learning.git
Set-Location Basic-Deep-Learning
powershell.exe -NoProfile -File .\skill\scripts\windows.ps1 -Action Check
powershell.exe -NoProfile -File .\skill\scripts\windows.ps1 -Action Install -ConfigureOmx
~~~

Install은 누락된 시스템 도구와 전용 Python 환경을 설치한다. `-ConfigureOmx`는 사용자 설정을 변경하므로 이미 OMX를 구성했다면 생략한다. 시스템 도구가 모두 설치되어 있으면 Install 대신 `-Action Prepare`만 사용한다. C 드라이브 공간이 부족하면 첫 실행 전에 `$env:DHODH_WINDOWS_HOME = 'D:\DL-runtime'`처럼 저장소 밖의 경로를 지정하고 이후에도 같은 설정을 쓴다.

### 로그인과 사전 점검

~~~powershell
codex login
omx.cmd doctor
powershell.exe -NoProfile -File .\skill\scripts\windows.ps1 -Action Verify
~~~

Verify는 유료 Solar 호출 없이 자료와 실행 환경을 검사한다. `audit_passed: true`와 `generated_reports: 0`을 확인한다.

### 보고서 작성

~~~powershell
powershell.exe -NoProfile -File .\skill\scripts\windows.ps1 -Action Start -PromptForKey
~~~

키는 터미널의 마스킹된 입력란에만 넣는다. OMX가 열리면 아래처럼 요청한다. 실제 작성에는 Upstage API 비용이 발생한다.

> 이 저장소의 스킬을 읽고 보고서를 작성하라. 근거를 추적할 수 없는 결과는 추가하지 마라.

새 파일은 [report](report/)에 저장된다. 이번 실행의 `experiment/report_audit/<실행 ID>/delivery.json`에서 파일명과 승인 여부를 확인한다. 검증 대기본은 승인본과 구분한다. [상세 안내](skill/references/windows-omx.md)에는 설치 목록, 기존 도구를 활용하는 방법, 인증·글꼴·렌더링 문제 해결 절차가 있다.
