"""File registry for six post-selection questions. No training or network in report preparation."""
STUDIES = {name: f"experiment/{name}/summary.json" for name in (
    "candidate_context", "selectivity", "aml_public", "stereo_sensitivity")}
CHARTS = {
    "experiment/aml_public/dhodh_dependency.png": (
        "skill/scripts/experiment/aml_public/analyze.py",
        ["experiment/aml_public/dhodh_depmap22q2.csv", STUDIES["aml_public"]],
        "DepMap 22Q2 DHODH gene effect, AML과 다른 혈액암 및 비혈액암 세포주 비교. 음의 방향이 큰 의존성을 뜻한다. 후보 투여 결과와 구분한다."),
    "experiment/candidate_context/matched_comparison.png": (
        "skill/scripts/experiment/candidate_context/figure.py",
        ["experiment/candidate_context/comparison.csv","experiment/candidate_context/analogue_deltas.csv", STUDIES["candidate_context"]],
        "기존 억제제 2개와 최초 후보·대안·후속 7개를 동일 조건으로 비교한 활성·GNINA·ADMET 예측. 단일 입력 재도킹과 기존 대표값을 구별한다."),
    "experiment/selectivity/cross_target_predictions.png": (
        "skill/scripts/experiment/selectivity/run.py",
        ["experiment/selectivity/candidate_cross_target_predictions.csv","experiment/selectivity/scaffold_5fold_metrics.csv", STUDIES["selectivity"]],
        "5개 표적별 독립 모델의 scaffold 5-fold RMSE와 최초 후보·대안 두 구조의 예측을 비교한다. 빈 원은 학습 최근접 유사도 0.40 미만이다. 실측 선택성과 구분한다."),
}

