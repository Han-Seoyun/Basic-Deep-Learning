"""Reproduce independent-test enrichment and ranking uncertainty for DHODH.

The official 253-compound scaffold holdout is used only for post-hoc evaluation.
No model, activity cutoff, or screening threshold is selected by this script.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import tempfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from PIL import Image


ROOT = Path(__file__).resolve().parents[2]
EXPERIMENT = ROOT / "experiment"
INPUT = EXPERIMENT / "research_analysis/test_similarity_error_diagnostics.csv"
SPLIT = EXPERIMENT / "training/DHODH_split.csv"
OUT = EXPERIMENT / "ranking_study"
ACTIVE_CUTOFF = 6.0
FRACTIONS = (0.01, 0.05, 0.10)
BOOTSTRAPS = 2000
BOOTSTRAP_SEED = 20261217
MODELS = {
    "AttentiveFP": "gnn_mean",
    "ExtraTrees": "ecfp_extratrees",
    "ChemBERTa": "chemberta_pred_pIC50",
    "Chemprop": "chemprop_pred_pIC50",
}
SEED_COLUMNS = ("gnn_seed17", "gnn_seed29", "gnn_seed43")
COLORS = {
    "AttentiveFP": "#4477AA",
    "ExtraTrees": "#228833",
    "ChemBERTa": "#CC6677",
    "Chemprop": "#AA3377",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stable_order(scores: np.ndarray, identifiers: np.ndarray) -> np.ndarray:
    """Descending score with a documented deterministic ID tie break."""
    return np.lexsort((identifiers.astype(str), -scores.astype(float)))


def enrichment(labels: np.ndarray, scores: np.ndarray, identifiers: np.ndarray,
               fraction: float) -> dict:
    labels = np.asarray(labels, dtype=bool)
    scores = np.asarray(scores, dtype=float)
    identifiers = np.asarray(identifiers).astype(str)
    if len(labels) == 0 or len(labels) != len(scores) or len(labels) != len(identifiers):
        raise ValueError("labels, scores and identifiers must have equal nonzero length")
    if not np.isfinite(scores).all() or not 0 < fraction <= 1:
        raise ValueError("finite scores and a fraction in (0, 1] are required")
    positives = int(labels.sum())
    if positives in (0, len(labels)):
        raise ValueError("enrichment requires both active and inactive observations")
    k = int(math.ceil(len(labels) * fraction))
    order = stable_order(scores, identifiers)
    selected = order[:k]
    hits = int(labels[selected].sum())
    prevalence = positives / len(labels)
    precision = hits / k
    recall = hits / positives
    boundary = scores[order[k - 1]]
    tied = int(np.isclose(scores, boundary, rtol=0, atol=1e-12).sum())
    tie_selected = int(np.isclose(scores[selected], boundary, rtol=0, atol=1e-12).sum())
    maximum_hits = min(k, positives)
    return {
        "fraction": fraction,
        "n": len(labels),
        "k_ceiling": k,
        "active_n": positives,
        "prevalence": prevalence,
        "hits": hits,
        "precision": precision,
        "recall": recall,
        "EF": precision / prevalence,
        "EF_random": 1.0,
        "EF_ceiling": (maximum_hits / k) / prevalence,
        "boundary_score": float(boundary),
        "boundary_tie_n": tied,
        "boundary_tie_selected_n": tie_selected,
        "boundary_tie_crosses_cutoff": bool(tied != tie_selected),
        "selected_ids": identifiers[selected].tolist(),
    }


def bootstrap_ef(labels: np.ndarray, scores: np.ndarray, identifiers: np.ndarray, fraction: float,
                 rng: np.random.Generator, replicates: int = BOOTSTRAPS) -> tuple[float, float]:
    """Ordinary compound bootstrap CI, conditional on this fixed holdout."""
    n = len(labels)
    values = []
    for _ in range(replicates):
        idx = rng.integers(0, n, n)
        sampled_labels = labels[idx]
        positives = int(sampled_labels.sum())
        if positives in (0, n):
            continue
        k = int(math.ceil(n * fraction))
        order = stable_order(scores[idx], identifiers[idx])[:k]
        precision = sampled_labels[order].mean()
        values.append(float(precision / sampled_labels.mean()))
    if len(values) < replicates * 0.99:
        raise ValueError("too many degenerate bootstrap samples")
    return tuple(float(x) for x in np.quantile(values, [0.025, 0.975]))


def load_holdout() -> pd.DataFrame:
    data = pd.read_csv(INPUT)
    split = pd.read_csv(SPLIT)
    required = {"chembl_id", "pIC50", "split", *MODELS.values(), *SEED_COLUMNS}
    missing = required - set(data.columns)
    if missing:
        raise ValueError("missing holdout columns: " + ", ".join(sorted(missing)))
    if len(data) != 253 or data.chembl_id.nunique() != 253 or set(data.split) != {"test"}:
        raise ValueError("ranking study requires the 253 unique official test compounds")
    official = set(split.loc[split.split == "test", "chembl_id"].astype(str))
    if official != set(data.chembl_id.astype(str)):
        raise ValueError("ranking rows differ from the frozen official test split")
    numeric = data[["pIC50", *MODELS.values(), *SEED_COLUMNS]].apply(
        pd.to_numeric, errors="coerce")
    if not np.isfinite(numeric.to_numpy()).all():
        raise ValueError("ranking study contains missing or nonfinite labels/predictions")
    return data.sort_values("chembl_id", kind="stable").reset_index(drop=True)


def analyse(data: pd.DataFrame) -> tuple[dict, pd.DataFrame, pd.DataFrame]:
    labels = data.pIC50.to_numpy() >= ACTIVE_CUTOFF
    ids = data.chembl_id.astype(str).to_numpy()
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    rows = []
    ranking_rows = []
    for model, column in MODELS.items():
        scores = data[column].to_numpy(float)
        order = stable_order(scores, ids)
        ranks = np.empty(len(data), dtype=int)
        ranks[order] = np.arange(1, len(data) + 1)
        for i, row in data.iterrows():
            ranking_rows.append({
                "model": model,
                "rank": int(ranks[i]),
                "chembl_id": row.chembl_id,
                "observed_pIC50": float(row.pIC50),
                "active_pIC50_ge_6": bool(row.pIC50 >= ACTIVE_CUTOFF),
                "predicted_pIC50": float(row[column]),
                "selected_top1pct": bool(ranks[i] <= math.ceil(len(data) * 0.01)),
                "selected_top5pct": bool(ranks[i] <= math.ceil(len(data) * 0.05)),
                "selected_top10pct": bool(ranks[i] <= math.ceil(len(data) * 0.10)),
            })
        for fraction in FRACTIONS:
            metric = enrichment(labels, scores, ids, fraction)
            low, high = bootstrap_ef(labels, scores, ids, fraction, rng)
            rows.append({
                "model": model,
                **{key: value for key, value in metric.items() if key != "selected_ids"},
                "EF_bootstrap_low": low,
                "EF_bootstrap_high": high,
            })
    metrics = pd.DataFrame(rows)
    ranking = pd.DataFrame(ranking_rows).sort_values(["model", "rank"], kind="stable")

    k5 = int(math.ceil(len(data) * 0.05))
    seed_sets = []
    for column in SEED_COLUMNS:
        seed_sets.append(set(ids[stable_order(data[column].to_numpy(float), ids)[:k5]]))
    jaccards = [len(seed_sets[i] & seed_sets[j]) / len(seed_sets[i] | seed_sets[j])
                for i in range(3) for j in range(i + 1, 3)]
    consensus = set.intersection(*seed_sets)
    summary = {
        "schema_version": 1,
        "purpose": "post-hoc ranking evaluation on the frozen official scaffold holdout",
        "selection_warning": "The test set was not used to select a model, cutoff, or screening threshold.",
        "activity_definition": "observed pIC50 >= 6",
        "test_n": int(len(data)),
        "active_n": int(labels.sum()),
        "inactive_n": int((~labels).sum()),
        "active_prevalence": float(labels.mean()),
        "fractions": list(FRACTIONS),
        "top_k_rule": "ceil(test_n * fraction)",
        "tie_rule": "predicted pIC50 descending, then chembl_id ascending; boundary ties are reported",
        "bootstrap": {
            "method": "ordinary compound bootstrap percentile interval",
            "replicates": BOOTSTRAPS,
            "seed": BOOTSTRAP_SEED,
            "interpretation": "sampling uncertainty conditional on this fixed holdout",
        },
        "attentivefp_seed_top5_stability": {
            "k": k5,
            "seed_columns": list(SEED_COLUMNS),
            "pairwise_jaccard": jaccards,
            "mean_pairwise_jaccard": float(np.mean(jaccards)),
            "all_three_consensus_n": len(consensus),
            "all_three_consensus_ids": sorted(consensus),
        },
        "models": {},
        "report_ready_interpretation": [
            "The official scaffold holdout contains 194 active compounds among 253 (76.68%), limiting the maximum EF to 1.304.",
            "At Top 5% (k=13), AttentiveFP and Chemprop retrieved 13 actives, ExtraTrees 12, and ChemBERTa 11.",
            "Bootstrap intervals overlap across models, so this post-hoc experiment does not establish model superiority.",
            f"AttentiveFP Top-5% rankings had mean pairwise seed Jaccard {np.mean(jaccards):.3f} and {len(consensus)}/{k5} all-seed consensus.",
        ],
        "source_files": {
            str(INPUT.relative_to(ROOT)).replace("\\", "/"): sha256(INPUT),
            str(SPLIT.relative_to(ROOT)).replace("\\", "/"): sha256(SPLIT),
        },
        "software": {
            "python": __import__("sys").version.split()[0],
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "matplotlib": matplotlib.__version__,
        },
        "visualization_method_reference": {
            "citation": "Kassis T, Agarwal V, He Y, Patel D, Brueckner AM. Scientific Agent Skills: A Library of Procedural Knowledge for Research Agents. arXiv:2609.00065 (2026).",
            "doi": "https://doi.org/10.48550/arXiv.2609.00065",
            "scope": "procedural visualization guidance only; not evidence for a scientific result",
        },
        "verification_policy": {
            "stored_artifact_hashes": "strict",
            "replayed_numeric_outputs": "strict",
            "software_version_or_replayed_pixel_difference": "warning",
        },
    }
    for model in MODELS:
        subset = metrics[metrics.model == model]
        summary["models"][model] = {
            f"EF_{int(row.fraction * 100)}pct": {
                "k": int(row.k_ceiling), "hits": int(row.hits),
                "precision": float(row.precision), "recall": float(row.recall),
                "EF": float(row.EF),
                "bootstrap_95pct": [float(row.EF_bootstrap_low), float(row.EF_bootstrap_high)],
                "EF_ceiling": float(row.EF_ceiling),
                "boundary_tie_n": int(row.boundary_tie_n),
                "boundary_tie_crosses_cutoff": bool(row.boundary_tie_crosses_cutoff),
            }
            for row in subset.itertuples()
        }
    return summary, metrics, ranking


def make_figure(metrics: pd.DataFrame, summary: dict, target: Path) -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 8.0, "axes.titlesize": 9.2,
        "axes.labelsize": 8.5, "legend.fontsize": 7.2, "figure.dpi": 120,
        "savefig.dpi": 300, "axes.edgecolor": "#6B7280", "axes.linewidth": 0.8,
    })
    # 6.732 inches is the report's 171 mm text width.  Explicit reservations
    # keep the document title, shared legend, panels and footnotes independent.
    fig, axes = plt.subplots(1, 2, figsize=(6.732, 4.6))
    fig.subplots_adjust(left=.09, right=.975, bottom=.235, top=.70, wspace=.46)
    fig.suptitle("Independent Holdout Enrichment and Ranking Uncertainty",
                 fontsize=12.5, fontweight="bold", y=.975)
    ax = axes[0]
    x = np.arange(len(FRACTIONS))
    offsets = np.linspace(-0.27, 0.27, len(MODELS))
    for offset, model in zip(offsets, MODELS):
        part = metrics[metrics.model == model].sort_values("fraction")
        y = part.EF.to_numpy()
        low = y - part.EF_bootstrap_low.to_numpy()
        high = part.EF_bootstrap_high.to_numpy() - y
        ax.errorbar(x + offset, y, yerr=np.vstack([low, high]), marker="o", ms=3.8,
                    capsize=2.5, lw=1.35, color=COLORS[model], label=model)
    ax.axhline(1, color="#444444", ls="--", lw=1, label="Random expectation")
    ceiling = metrics[metrics.model == "AttentiveFP"].sort_values("fraction").EF_ceiling
    ax.plot(x, ceiling, color="#999999", marker="_", ls=":", lw=1.4, label="Theoretical ceiling")
    ax.set(xticks=x, xticklabels=[f"Top {int(f*100)}%\n(k={math.ceil(summary['test_n']*f)})" for f in FRACTIONS],
           ylabel="Enrichment Factor", title="A  EF with bootstrap 95% intervals")
    ax.grid(axis="y", color="#D1D5DB", lw=0.7, alpha=0.8)
    ax.spines[["top", "right"]].set_visible(False)
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(handles, labels, frameon=False, ncol=3, loc="upper center",
               bbox_to_anchor=(.5, .905), columnspacing=1.25, handlelength=2.4)

    ax = axes[1]
    part = metrics[np.isclose(metrics.fraction, 0.05)].copy()
    models = list(MODELS)
    bars = ax.barh(models, [int(part.loc[part.model == m, "hits"].iloc[0]) for m in models],
                   color=[COLORS[m] for m in models], height=0.62)
    max_hits = int(part.EF_ceiling.iloc[0] * part.prevalence.iloc[0] * part.k_ceiling.iloc[0])
    ax.axvline(max_hits, color="#444444", ls=":", lw=1.2)
    for bar, model in zip(bars, models):
        row = part[part.model == model].iloc[0]
        ax.text(.35, bar.get_y() + bar.get_height()/2,
                f"{int(row.hits)}/{int(row.k_ceiling)} active  ·  P {row.precision:.2f}",
                va="center", fontsize=7.3, color="white", fontweight="bold")
    stability = summary["attentivefp_seed_top5_stability"]
    ax.set(xlabel="Observed actives in Top 5% (k=13)",
           title="B  Top-5% active yield\n"
                 f"AF seeds: J={stability['mean_pairwise_jaccard']:.2f}  ·  "
                 f"common {stability['all_three_consensus_n']}/{stability['k']}",
           xlim=(0, int(part.k_ceiling.iloc[0]) + 1.2))
    ax.invert_yaxis()
    ax.grid(axis="x", color="#D1D5DB", lw=0.7, alpha=0.8)
    ax.spines[["top", "right"]].set_visible(False)
    fig.text(.09, .105,
             "Frozen scaffold holdout n=253; active = observed pIC50 >= 6; prevalence 76.68%; "
             "original-sample EF ceiling 1.304.", fontsize=6.8, color="#374151")
    fig.text(.09, .065,
             "Bootstrap resamples change active prevalence, so an interval may exceed the original-sample ceiling.",
             fontsize=6.8, color="#374151")
    fig.text(.09, .025,
             "Intervals describe holdout sampling uncertainty, not prospective hit rate or model superiority.",
             fontsize=6.8, color="#374151")
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(target, dpi=300, facecolor="white")
    plt.close(fig)


def write_outputs(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    data = load_holdout()
    summary, metrics, rankings = analyse(data)
    # These archived artifacts use CRLF and are verified byte-for-byte.
    metrics.to_csv(directory / "enrichment_metrics.csv", index=False, encoding="utf-8", lineterminator="\r\n")
    rankings.to_csv(directory / "test_rankings.csv", index=False, encoding="utf-8", lineterminator="\r\n")
    make_figure(metrics, summary, directory / "holdout_enrichment.png")
    summary["artifacts"] = {
        "enrichment_metrics.csv": sha256(directory / "enrichment_metrics.csv"),
        "test_rankings.csv": sha256(directory / "test_rankings.csv"),
        "holdout_enrichment.png": sha256(directory / "holdout_enrichment.png"),
    }
    (directory / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\r\n")


def scientific_summary(value: dict) -> dict:
    """Remove renderer metadata while preserving every scientific result."""
    return {key: item for key, item in value.items() if key not in {"software", "artifacts"}}


def verify() -> None:
    required = ("summary.json", "enrichment_metrics.csv", "test_rankings.csv", "holdout_enrichment.png")
    if any(not (OUT / name).is_file() for name in required):
        raise ValueError("ranking study outputs are incomplete")
    saved = json.loads((OUT / "summary.json").read_text(encoding="utf-8"))
    for name, digest in saved["artifacts"].items():
        if sha256(OUT / name) != digest:
            raise ValueError(f"changed ranking artifact: {name}")
    warnings = []
    pixel_match = False
    with tempfile.TemporaryDirectory(prefix="ranking_verify_") as folder:
        replay = Path(folder)
        write_outputs(replay)
        for name in ("enrichment_metrics.csv", "test_rankings.csv"):
            if (OUT / name).read_bytes() != (replay / name).read_bytes():
                raise ValueError(f"ranking replay differs: {name}")
        regenerated_summary = json.loads((replay / "summary.json").read_text(encoding="utf-8"))
        if scientific_summary(saved) != scientific_summary(regenerated_summary):
            raise ValueError("ranking replay scientific summary differs")
        if saved.get("software") != regenerated_summary.get("software"):
            warnings.append("software versions differ; numeric replay still matches")
        with Image.open(OUT / "holdout_enrichment.png") as original, \
             Image.open(replay / "holdout_enrichment.png") as regenerated:
            pixel_match = original.size == regenerated.size and np.array_equal(
                np.asarray(original), np.asarray(regenerated))
            if not pixel_match:
                warnings.append("replayed figure pixels differ; stored hash and numeric replay still match")
    print(json.dumps({
        "verified": True, "test_n": saved["test_n"], "active_n": saved["active_n"],
        "models": list(saved["models"]), "figure": "experiment/ranking_study/holdout_enrichment.png",
        "figure_pixel_match": pixel_match, "warnings": warnings,
    }, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        verify()
    else:
        write_outputs(OUT)
        verify()


if __name__ == "__main__":
    main()
