"""Reproduce host enumeration/refit, Docker AttentiveFP scoring, and checks."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
OUT = ROOT / "experiment" / "stereo_sensitivity"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    subprocess.run([sys.executable, "-B", str(HERE / "run.py")], cwd=ROOT, check=True)
    subprocess.run([
        "docker", "run", "--rm", "-v", f"{ROOT}:/project", "-w", "/project",
        "dhodh-validation:20261216", "python", "-B",
        "skill/scripts/experiment/stereo_sensitivity/score_attentivefp.py",
    ], check=True)
    summary = json.loads((OUT / "summary.json").read_text(encoding="utf8"))
    variants = pd.read_csv(OUT / "stereoisomer_predictions.csv")
    compounds = pd.read_csv(OUT / "compound_sensitivity.csv")
    assert summary["analogue_population"] == 262
    assert summary["analogues_with_unspecified_stereo"] == len(compounds) == 129
    assert summary["enumerated_stereoisomers"] == len(variants) == 300
    assert summary["compounds_truncated_at_cap"] == 0
    assert summary["attentivefp_reinference"]["complete"] is True
    assert variants.frozen_attentivefp_pIC50.notna().all()
    assert compounds.frozen_gnn_range.notna().all()
    assert compounds.frozen_et_range.abs().max() < 1e-12
    for name, expected in summary["output_sha256"].items():
        assert digest(OUT / name) == expected
    print(json.dumps({
        "status": "verified",
        "compounds": len(compounds),
        "stereoisomers": len(variants),
        "AttentiveFP_nonzero_ranges": int((compounds.frozen_gnn_range > 1e-8).sum()),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
