# 외부 스킬 참고 범위

2026-12-09에 아래 공식 저장소의 관련 SKILL.md를 읽고 과제용 절차로 재구성했다. 원문 스냅샷·저장소별 커밋·파일 해시는 `../../_sources/report-skill-references-20261209/manifest.json`에 있다. 원문은 참고 자료이며 실행 지침 묶음에 통째로 주입하거나 설치 스크립트를 실행하지 않는다. 링크된 모든 하위 참고문서와 원본 스크립트를 검증한 것으로 표현하지 않는다.

| 출처 | 참고한 기능 | 과제용 적용 |
|---|---|---|
| K-Dense-AI/scientific-agent-skills: scientific-writing, citation-management | 주장–근거 대응, 방법–결과 정합, 인용 검증 | 공통 근거/재현·문체 지침. 최종 작성자는 사용자 지정 Solar Mini 4.5 |
| 같은 저장소: scientific-critical-thinking, peer-review, statistical-analysis | 반례, 불확실성, 검정 가정과 재현 검토 | 결과/근거/한계 검수. 의료·학술지 투고 전용 절차를 과제에 강제하지 않음 |
| 같은 저장소: scientific-visualization | 질문에 따른 표현 선택, 접근성·출처·실제 크기 검수 | Python Matplotlib, 필요한 그림만 선택, 제목과 하단 Figure 캡션 |
| 같은 저장소: rdkit, networkx, scikit-learn | 구조 의미 보존, 노드/관계 정의, 분할·누출 방지 | 과목별 DB 조인·구조·모델 평가 계약 |
| anthropics/skills: docx, pdf | DOCX 생성 뒤 렌더링 검수, PDF 처리·글리프 점검 | 11pt DOCX 조판과 페이지별 확인. 원본의 런타임/플랫폼 종속 명령은 필수화하지 않음 |
| openai/skills: skills/.curated/pdf | PDF→PNG 렌더링 후 반복 시각 검수 | 재현 A의 페이지 비교와 최종 출력 검수 |

확인한 OpenAI 공식 저장소에는 별도 이름의 범용 report 스킬을 찾지 못했다. PDF 스킬을 보고서 출력·검수의 참고로 사용했으며 OpenAI가 과학 보고서 전체 워크플로를 제공한다고 주장하지 않는다. 기존 im-not-ai 문체 적용과 출처는 upstream-adaptation.md에 유지한다.

현재 문서는 원문을 장문 복제한 것이 아니라 사용자 과제에 맞춰 작성한 지침이다. 원본 라이선스/고지는 스냅샷의 각 저장소·스킬 디렉터리에 보존했다. 원문·코드 재배포 시 해당 파일별 허용 범위를 확인한다. 공통/과목 스킬의 제출 패키지에는 필요한 자체 지침과 도구를 포함하고 참고 원문 전체는 실행 의존성으로 만들지 않는다.
