# 실험 데이터 계약

manifest.json: schema_version=1, artifacts 배열. 각 항목은 path(프로젝트 상대 경로), role, sha256, description. 경로 이탈과 해시 불일치는 오류이다. report.py는 등록된 UTF-8 JSON/CSV/MD/TXT만 모델 입력에 넣으며 PNG는 파일명과 설명을 전달한다. 총 텍스트는 250,000자 이하로 요약해서 등록한다. 수백만 행 CSV를 LLM에 보내지 않는다. 원자료와 재실행 코드는 별도 보관하고 다운로드 주소·해시를 기록한다.

제출용 생성 필수 role:
- admet_summary: 실제 추론 수/실패/버전/가중치/입력/단위 관련 근거. 현재 저장된 검증 기록은 과거 실행의 검증이며 현 머신 재검증과 구분.
- target: 질환, 작용 방향(억제/활성화), 유전자/UniProt, PDB, 종, 변이, chain, 해상도, 공결정 리간드, 선택 이유, 1차 출처 URL. PDB 준비 전후 파일 해시 및 결손·물·보조인자·양성자화 처리.
- docking: GNINA 버전/바이너리 해시, receptor/ligand 해시, box, seed, exhaustiveness, CNN 설정, 하드웨어/소요시간, 재도킹 RMSD 정의와 결과, 실패 내역, 후보별 affinity/CNNscore/CNNaffinity. 포즈 파일도 보존.
- selection: 순차 단계별 입출력/탈락/누락 수, endpoint 임계값·단위·방향·근거, 중복/염 처리, 랭킹·동률 처리·다양성 방법, 민감도 분석. 실패/누락을 통과로 취급하지 않음. 사후 임계값 변경도 기록.
- candidates: 최종 후보 ID/canonical isomeric SMILES, scaffold, 후보별 ADMET 및 도킹 값, 순위와 선택 이유를 뒷받침하는 수치.
- figure: 최소 한 개의 실제 결과 PNG. 권장: 선별 흐름, 분포 전후 비교, ADMET-도킹 trade-off, 최종 2D 구조, 탐색 다양성.

모든 추가 모델: 모델 ID/revision/가중치 해시, 실행 명령, seed, 입력·출력 건수, 오류, 자원·시간. 실제 사용 모델만 보고한다. REINVENT는 valid/unique/novel 수와 비율, novelty 비교 집합, scaffold 수, seed 구조 유사도를 기록. 출력만 있는 경우 합성 가능성/특허 신규성까지 주장하지 않는다.

등록 예: {"path":"experiment/target.json","role":"target","sha256":"실제 파일 SHA256","description":"검증한 질환 및 구조 선택 근거"}. 빈 껍데기 파일로 필수 role을 충족시키지 않는다. 자동 검사는 존재/해시와 형식의 1차 검사이며 과학적 타당성 검토를 대신하지 않는다.
