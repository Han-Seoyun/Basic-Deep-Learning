# 제출본 재현 범위

## 보고서 준비

Windows 설치와 OMX 실행은 [환경 준비 안내](windows-omx.md)를 따른다. 기준 PC는 CPython 3.12.1이다. Windows 실행기는 CPython 3.12 x64와 [고정 패키지](../scripts/requirements-windows.lock.txt)를 사용한다. 원본 바이트가 유지되도록 Git의 줄바꿈 변환을 끈다. 프로젝트 루트에 experiment와 skill만 있어도 실행할 수 있다.

보고서 작성 요청은 [첨부 자료로 보고서 재현](../SKILL.md)을 따른다. 다음은 그중 오프라인 준비 단계다.

1. `experiment/reproduction.json`에 등록된 입력과 코드의 SHA-256을 검증한다.
2. `replay_filters.py`가 2,899,766행의 조건별 실패 비트를 판독한다. 입력 오류, 결측, 물성, 용해도, 독성 순으로 첫 제외 사유를 판정한다. 통과 ID와 구조 제외 10,204건 및 활성 예측 158,621건이 일치해야 한다. 이에 앞서 numeric_replay.py가 입력 정렬, 실제 물성·용해도·독성 연속값 9열 및 상태·가용성으로 각 행의 모든 실패 비트를 재계산한다. 원본 표의 나머지 항목은 [원본 추출 절차](experiment/expanded_screen/filters/README.md)를 참고한다.
3. `replay_screen.py`가 두 모델 예측값과 차이, 골격별 정렬, 3D 준비 제외 87건, 상태 3,879개와 GNINA 매핑, 무효 상태 6개를 검증한다. 대표 상태는 CNNscore 내림차순과 상태 ID 오름차순으로 고른다. 이후 2,507개 모물질에서 네 가지 Pareto 집합과 모델 차이·유사도의 교집합을 다시 구한다. 대표 포즈 22항목은 별도 진단이다.
4. `seeded_reinvent.py`가 후속 Mol2Mol 원시 출력을 다시 읽어 모물질 연결과 유효성, 중복, 골격 및 유사도를 검증한다. `check_figures.py`는 기준 환경에서 4개 그림을 다시 그려 저장된 PNG와 수치를 비교한다. 다른 환경의 검증 범위는 아래와 같다.
5. `prepare_analysis.py`가 새 실행 폴더와 단계별 JSON을 만들고 `report.py prepare`가 한국어 지침과 근거를 결합한다. 최초 자료 감사에서 이전 도킹 전 기록을 식별한 뒤 확대 결과를 포함한 실행별 감사에서 누락과 해시 불일치가 0건이어야 한다. 종료 조건은 최종 `ready_for_generation: true`와 `Offline preparation complete`다. Solar API 호출은 없다.

이 과정은 저장된 모델 예측에서 결정을 재현한다. 전체 ADMET 추론, 학습, 3D 좌표 생성, GNINA 재도킹과 PoseBusters 재계산은 수행하지 않는다. 과거 경로는 원본 출처 표기다. 그림 파일의 바이트 비교에는 폰트 래스터라이저와 패키지 버전도 영향을 준다.

## 후보 기반 생성 모델 재실행

일반 재현 환경과 별도의 Windows CPython 3.12 환경에서 [REINVENT4](https://github.com/MolecularAI/REINVENT4) 4.8.24 소스와 [해당 환경의 패키지](../scripts/mol2mol-requirements.txt)를 사용한다. CPU 두 스레드로 실행했으며 설치된 Torch 빌드에는 CUDA가 포함된다. 원본 가중치는 [Zenodo 배포본](https://zenodo.org/records/20701824/files/pubchem_ecfp4_with_count_with_rank_reinvent4_dict_voc.prior)이다. 모델 재실행 시 로컬의 모델 경로를 지정한다. 저장된 생성 결과의 오프라인 검증에는 가중치가 필요하지 않다. 가중치와 패키지 설치를 마친 뒤 다음 명령을 실행한다.

```powershell
python skill/scripts/seeded_reinvent.py --prior PATH_TO_PRIOR
```

샘플링 설정은 `experiment/generated/seeded/sampling.json`에 있다. 코드가 선별 CSV에서 단일 우선 후보를 가져와 임시 위치에 parent.smi를 저장하고 공식 Mol2Mol 모델을 실행한다. 고정 시드 20261215, 512회, multinomial, 온도 1, SMILES 무작위화 및 자동 중복 제거 해제. 원본과 재생성 파일이 다르면 중단한다. 동일 시드도 다른 기기나 라이브러리에서 동일 바이트를 보장하지 않는다.

구조는 RDKit canonical isomeric SMILES로 중복을 제거하고 원본과 같은 구조를 제외한다. 비어 있지 않은 Murcko 골격을 세고 Morgan 반경 2, 2048비트, chirality 제외로 모물질과의 Tanimoto 중앙값을 구한다. 원래의 무조건부 prior 생성물과 정확히 일치하는 구조만 중복으로 표시한다. 생성 구조에 대한 활성·ADMET·도킹 또는 특허 신규성 평가는 이 단계의 범위 밖이다.

기존 영문 그림은 다음 오프라인 준비 실행 시 한국어 그림으로 전환한다. 원본 그림과 한국어 렌더링 결과는 각각 고정된 SHA-256으로 검증한다. --validate-only는 기존 파일을 변경하지 않는다.

## 선정 후 유사체 평가

[후속 평가 절차](experiment/analogue_evaluation/README.md)에 새 추론과 저장값 검증을 구분했다. 재현 모듈은 저장된 활성·ADMET·도킹 자료에서 유사체 262개와 골격 104종의 판정 및 집계를 다시 계산하고 기존 결과표와 비교한다.


## 추가 검증의 실행 계약

1. [입력 목록](../../experiment/reproduction.json)의 전체 등록 파일과 [보고서 근거 목록](../../experiment/manifest.json)의 경로·역할·해시를 구분해 대조한다. 등록 개수는 목록에서 직접 계산한다. 연속값 9개와 가용성에서 원래 행별 판정 마스크를 모두 재계산하고 기존 선별을 독립 재생한다.
2. skill/scripts/experiment/robustness/analyze.py --check는 원래 두 Pareto 집합에 대해 ID 전수 일치와 3회 생성 결과의 재집계를 검사한다. validation_figures.py --check는 두 교차검증의 그룹 독립성, 학습에서 제외된 시험 ID, checkpoint 30개, 집계 RMSE, 잔차 분위수, 실측 장치별 반복, 대조군 AUROC와 그림을 검증한다.
3. report.py prepare가 만드는 prepared_request.json이 실제 최초 요청 구조다. 보고서 작성 요청이면 같은 절차에서 작성까지 이어진다. 오류가 있을 때만 직전 Solar 답변과 검사 결과를 전달해 동일 모델 MAX로 최대 두 번 더 요청할 수 있다. 이력과 본문 해시가 일치해야 렌더링된다. 생성 결과, 결론과 문헌 근거, 렌더링 상태를 구분한다.
4. 격리 시험으로 교수자 환경을 점검한다. 임시 디렉터리에 skill과 experiment만 복사하고 API 키를 제거한 후 Python 감사 훅으로 원 프로젝트 열람과 네트워크를 차단한다. DOCX·응답이 새로 생기면 실패한다. 저장 결과의 재집계와 프롬프트 조립까지가 범위다. 사전 설치된 패키지와 Windows 글꼴은 사용한다.
5. 원시 재학습·설비별 시간 측정과 docking은 [실험별 절차](experiment/robustness/README.md)에서 분리한다. 원시 재실행은 별도의 복사본을 사용한다. 계산 시간과 생성 순서는 달라질 수 있어 제출 증거의 해시를 자동 갱신하지 않는다.


## 실행 위치와 실패 복구

- 저장 결과 기반 재현에서는 원시 학습이나 도킹 프로그램을 실행하지 않는다. 실험별 문서의 과거 경로는 수집 당시 출처다. 보고서 작성과 검산의 기준은 현재 스킬 및 실험 입력 목록이다.
- 시스템 임시 경로와 프로젝트 부모 경로 중 제출본 밖의 쓰기 가능한 위치를 선택한다. 복사할 자료의 크기에 조판·로그 작성 여유 공간을 더해 검사한다. 자식 프로세스의 임시 경로도 해당 실행 전용으로 설정한다.
- 검사 사본에서 등록된 파생 파일을 다시 만들었다면 원래 SHA-256과 일치해야 한다. 원자료 불일치는 파일 경로와 함께 원인을 밝히고 중단한다. 작업 사본 밖의 원본과 이전 보고서는 갱신하지 않는다.
- 자료 준비 및 교정에서는 같은 과목 근거 묶음을 쓴다. 순위 검증은 ranking_study/summary.json에서 [집계 코드](../scripts/course_evidence.py)가 만든 holdout_enrichment를 사용한다. 모델별 EF, 분모, 동률 기준과 bootstrap 구간을 확인한다. 최초 요청을 보내기 전에 근거 구성과 실제 요청의 일치를 검사한다.
- 실행별 delivery.json의 최종 상태, 실패 원인과 재시도 가능 여부를 확인한다. 검증 대기본은 manuscript_checks가 가리키는 저장 원고의 검사 결과를 이용한다. last_request에는 마지막 호출 단계가 기록된다. 교정 응답의 출력 한도 도달 횟수를 원고 오류 건수로 집계하지 않는다. 첫 전송 이전의 실패는 원인을 제거한 뒤 재시도한다. 응답을 받지 못했어도 이미 전송을 시도했다면 유료 중복 실행 방지를 유지한다.

## 환경에 따른 검증 범위

- 차트 원본에는 맑은 고딕과 고정 패키지를 사용했다. 기준 폰트가 없는 환경에서는 이미 등록된 차트와 입력 자료의 해시, 집계 수치와 추가 검증 통계를 대조한다. 재렌더링을 수행하지 않은 그림은 픽셀 일치로 집계하지 않는다. 글꼴 차이를 이유로 수치나 원본 이미지의 무결성 오류를 허용하지 않는다.
- DOCX 본문은 설치된 Noto Sans CJK KR, Noto Sans KR, Malgun Gothic, AppleGothic 중 하나를 쓴다. 자동 페이지 검사는 Windows의 Word와 pywin32를 우선 사용한다. 이 경로를 사용할 수 없으면 LibreOffice의 soffice와 Poppler의 pdftoppm을 사용한다. 렌더러가 확인한 배치 오류는 다른 렌더러로 우회하지 않는다.
- 렌더링·페이지별 측정이 불가능하면 사유를 남기고 승인하지 않는다. 이번 실행의 완결 원고는 검증 대기 DOCX로 보존한다. 완결본이 없으면 Solar 응답 본문에서 읽을 수 있는 문단과 완성된 도표를 부분 원고로 전달한다. 추론·교정 명령·다른 실행의 원고를 섞지 않는다. 원고가 전혀 없으면 별도 오류 기록 DOCX를 전달한다. 부분 원고와 오류 기록은 모두 미승인이다. 자세한 [교정 및 종료 조건](../SKILL.md)과 [판정 계약](modules/contracts.md)을 따른다.

## 스킬을 수정하는 제출자용 점검

[무결성 도구](../scripts/skill_integrity.py)는 일반 실행에서 읽기만 한다. 제출자가 변경 내용을 검토한 후에만 이 도구의 --sync-skill 옵션으로 변경된 스킬 파일을 등록한다. 기존 실험 자료의 해시 불일치나 등록된 파일 누락이 있으면 갱신을 거부한다. 받아서 재현하는 에이전트는 해시를 변경하지 않는다. 제출 전에는 [격리 시험](../scripts/test_isolated_replay.py)을 실행해 원본 접근과 네트워크가 차단된 새 사본에서 요청 준비, 과학 검산, 모의 교정 및 판정 경로를 확인한다.
