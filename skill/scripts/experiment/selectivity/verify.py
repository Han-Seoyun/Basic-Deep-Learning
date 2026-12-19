"""Fail-fast integrity checks for the cross-target prediction audit."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[4]
OUT = ROOT / "experiment" / "selectivity"
TARGETS = {"DHODH", "MEN1", "ENPP1", "WEE1", "KDM1A"}


def main() -> None:
    summary = json.loads((OUT / "summary.json").read_text(encoding="utf-8"))
    pred = pd.read_csv(OUT / "candidate_cross_target_predictions.csv")
    metrics = pd.read_csv(OUT / "scaffold_5fold_metrics.csv")
    assert set(metrics.target) == TARGETS
    assert metrics.target.is_unique
    assert (metrics.n == metrics.n_compounds).all()
    assert np.isfinite(metrics[["MAE", "RMSE", "R2", "Spearman"]]).all().all()
    assert pred.groupby("candidate_id").target.nunique().eq(5).all()
    assert set(pred.target) == TARGETS
    assert pred.candidate_id.nunique() == summary["queries"]["count"] == 9
    assert set(pred.structural_support_ge_0_40.unique()) <= {True, False}
    assert (OUT / "cross_target_predictions.png").stat().st_size > 50_000
    assert "not experimental target selectivity" in summary["scope"]
    print(json.dumps({"status": "pass", "targets": 5, "queries": 9,
                      "prediction_rows": int(len(pred))}))


if __name__ == "__main__":
    main()
