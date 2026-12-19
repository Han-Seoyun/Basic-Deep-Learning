"""Cross-target activity prediction audit for the selected DHODH candidates.

This is a target-specific modelling comparison, not an experimental selectivity
assay.  Each model is fitted only to the curated measurements for its target.
"""
from __future__ import annotations

import csv
import hashlib
import json
import platform
from pathlib import Path

import numpy as np
import pandas as pd
import rdkit
import sklearn
import matplotlib.pyplot as plt
from rdkit import Chem, DataStructs
from rdkit.Chem import rdFingerprintGenerator
from scipy.stats import spearmanr
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GroupKFold


ROOT = Path(__file__).resolve().parents[4]
EXP = ROOT / "experiment"
OUT = EXP / "selectivity"
TRAIN = EXP / "training"
TARGETS = ["DHODH", "MEN1", "ENPP1", "WEE1", "KDM1A"]
SEED = 20261219
FP = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fingerprint(smiles: str):
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        raise ValueError(f"invalid SMILES: {smiles}")
    return FP.GetFingerprint(mol)


def matrix(fps) -> np.ndarray:
    array = np.zeros((len(fps), 2048), dtype=np.uint8)
    for row, fp in enumerate(fps):
        DataStructs.ConvertToNumpyArray(fp, array[row])
    return array


def forest() -> ExtraTreesRegressor:
    return ExtraTreesRegressor(
        n_estimators=300, min_samples_leaf=2, max_features=0.5,
        random_state=SEED, n_jobs=-1,
    )


def metric(y, pred) -> dict:
    rho = spearmanr(y, pred).statistic
    return {
        "n": int(len(y)),
        "MAE": float(mean_absolute_error(y, pred)),
        "RMSE": float(np.sqrt(mean_squared_error(y, pred))),
        "R2": float(r2_score(y, pred)),
        "Spearman": None if not np.isfinite(rho) else float(rho),
    }


def candidates() -> pd.DataFrame:
    primary = pd.read_csv(EXP / "robustness" / "candidates.csv").rename(
        columns={"id": "candidate_id", "canonical_smiles": "smiles"}
    )[["candidate_id", "smiles"]]
    analogue = pd.read_csv(EXP / "analogue_evaluation" / "analogue_results.csv")
    analogue = analogue[analogue.exploratory_hit.astype(bool)].rename(
        columns={"id": "candidate_id"}
    )[["candidate_id", "smiles"]]
    return pd.concat([primary, analogue], ignore_index=True).drop_duplicates("candidate_id")


def draw(pred,met):
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":9})
    # Compact report-ready diagnostic. Predictions are shown by target without
    # presenting their differences as an experimentally calibrated margin.
    focus_ids = ["CHEMBL4931814", "CHEMBL5952135"]
    focus = pred[pred.candidate_id.isin(focus_ids)].copy()
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.7), constrained_layout=True)
    colors = {"CHEMBL4931814": "#D62728", "CHEMBL5952135": "#0072B2"}
    xpos = np.arange(len(TARGETS))
    for offset, cid in zip((-0.12, 0.12), focus_ids):
        rows = focus[focus.candidate_id == cid].set_index("target").loc[TARGETS]
        face = [colors[cid] if ok else "white" for ok in rows.structural_support_ge_0_40]
        axes[0].scatter(xpos+offset,rows.predicted_pIC50,s=55,facecolors=face,
                        edgecolors=colors[cid],linewidths=1.7,label=cid,zorder=3)
    axes[0].set_ylim(min(focus.predicted_pIC50)-0.33,max(focus.predicted_pIC50)+0.15)
    axes[0].axhline(6, color="#777777", linewidth=0.9, linestyle="--")
    axes[0].set_xticks(xpos, TARGETS, rotation=25, ha="right")
    axes[0].set_ylabel("Model-specific predicted pIC50")
    axes[0].set_title("Cross-target computational hypotheses")
    axes[0].grid(axis="y", alpha=0.22)
    axes[0].legend(frameon=False, fontsize=7)
    axes[0].text(0.01, 0.02, "Open circles: nearest training Tanimoto < 0.40",
                 transform=axes[0].transAxes, fontsize=7, color="#555555")

    axes[1].bar(xpos, met.set_index("target").loc[TARGETS, "RMSE"],
                color="#6A8CAF", width=0.68)
    axes[1].set_xticks(xpos, TARGETS, rotation=25, ha="right")
    axes[1].set_ylabel("Scaffold 5-fold RMSE (pIC50)")
    axes[1].set_title("Target-specific model validation")
    axes[1].grid(axis="y", alpha=0.22)
    fig.suptitle("Candidate cross-target predictions and model reliability", fontsize=12)
    fig.savefig(OUT / "cross_target_predictions.png", dpi=300, facecolor="white")
    plt.close(fig)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    query = candidates()
    qfps = [fingerprint(s) for s in query.smiles]
    qx = matrix(qfps)
    predictions, metrics, sources = [], [], []

    for target in TARGETS:
        source = TRAIN / f"{target}_curated.csv"
        df = pd.read_csv(source).dropna(subset=["canonical_smiles", "pIC50", "scaffold"])
        fps = [fingerprint(s) for s in df.canonical_smiles]
        x, y = matrix(fps), df.pIC50.to_numpy(float)
        groups = df.scaffold.astype(str).to_numpy()
        oof = np.full(len(df), np.nan)
        fold_id = np.full(len(df), -1)
        splitter = GroupKFold(n_splits=5)
        for fold, (tr, te) in enumerate(splitter.split(x, y, groups)):
            model = forest().fit(x[tr], y[tr])
            oof[te] = model.predict(x[te])
            fold_id[te] = fold
        row = {"target": target, "n_compounds": int(len(df)),
               "n_scaffolds": int(df.scaffold.nunique())}
        row.update(metric(y, oof))
        metrics.append(row)

        model = forest().fit(x, y)
        qpred = model.predict(qx)
        nearest = []
        for fp in qfps:
            sims = DataStructs.BulkTanimotoSimilarity(fp, fps)
            nearest.append(float(max(sims)))
        # A descriptive in-domain flag anchored to the target's OOF-like support
        # distribution is intentionally avoided: full-train self similarity is 1.
        # The fixed 0.40 flag is only a structural-support descriptor.
        for idx, candidate in query.iterrows():
            predictions.append({
                "candidate_id": candidate.candidate_id,
                "target": target,
                "predicted_pIC50": float(qpred[idx]),
                "nearest_target_training_tanimoto": nearest[idx],
                "structural_support_ge_0_40": bool(nearest[idx] >= 0.40),
            })
        sources.append({"path": str(source.relative_to(ROOT)).replace("\\", "/"),
                        "sha256": sha256(source), "rows": int(len(df))})

    pred = pd.DataFrame(predictions)
    met = pd.DataFrame(metrics)
    pred.to_csv(OUT / "candidate_cross_target_predictions.csv", index=False)
    met.to_csv(OUT / "scaffold_5fold_metrics.csv", index=False)

    draw(pred,met)

    primary = pred[pred.candidate_id == "CHEMBL4931814"].set_index("target")
    alternative = pred[pred.candidate_id == "CHEMBL5952135"].set_index("target")
    summary = {
        "scope": "Five independent target-specific ECFP ExtraTrees regressors. This is a computational cross-target activity hypothesis, not experimental target selectivity.",
        "method": {
            "endpoint": "Target-specific curated pIC50; source assays and experimental conditions differ by target.",
            "fingerprint": "Morgan/ECFP radius 2, 2048 bits",
            "regressor": "ExtraTrees: 300 trees, min_samples_leaf 2, max_features 0.5",
            "validation": "5-fold GroupKFold by nonchiral Murcko scaffold",
            "seed": SEED,
            "structural_support": "Nearest Tanimoto to each target's complete curated training set; >=0.40 is a descriptor, not a validated cross-target applicability threshold.",
        },
        "models": metrics,
        "queries": {
            "count": int(query.candidate_id.nunique()),
            "primary": "CHEMBL4931814",
            "alternative": "CHEMBL5952135",
            "generated_priority_ids": sorted(set(query.candidate_id) - {"CHEMBL4931814", "CHEMBL5952135"}),
        },
        "primary_predictions": primary[["predicted_pIC50", "nearest_target_training_tanimoto", "structural_support_ge_0_40"]].reset_index().to_dict("records"),
        "alternative_predictions": alternative[["predicted_pIC50", "nearest_target_training_tanimoto", "structural_support_ge_0_40"]].reset_index().to_dict("records"),
        "interpretation_contract": [
            "Compare each prediction with that target model's scaffold-holdout error and structural support.",
            "Do not subtract pIC50 predictions across target models as an experimental selectivity margin because assay composition and model calibration differ.",
            "Use the results to prioritize direct biochemical counter-screening against DHODH and the four alternative proteins.",
            "A low off-target prediction is insufficient to claim selectivity, safety, or absence of polypharmacology.",
        ],
        "sources": sources,
        "software": {"python": platform.python_version(), "rdkit": rdkit.__version__, "scikit_learn": sklearn.__version__},
        "outputs": ["candidate_cross_target_predictions.csv", "scaffold_5fold_metrics.csv", "cross_target_predictions.png", "summary.json"],
    }
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"outputs": summary["outputs"], "metrics": metrics}, ensure_ascii=False))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--figure-only",action="store_true")
    if parser.parse_args().figure_only:
        draw(pd.read_csv(OUT / "candidate_cross_target_predictions.csv"),
             pd.read_csv(OUT / "scaffold_5fold_metrics.csv"))
    else:
        main()