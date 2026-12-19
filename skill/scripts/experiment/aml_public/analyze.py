#!/usr/bin/env python3
"""Reproduce the public AML DHODH-dependency analysis.

The committed source slice is sufficient for offline replay.  ``--input-dir``
is used only when rebuilding the slice from the extracted DepMap 22Q2 R data.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu


ROOT = Path(__file__).resolve().parents[4]
OUT = ROOT / "experiment" / "aml_public"
SOURCE = OUT / "dhodh_depmap22q2.csv"
SEED = 20261219


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def groups_for(frame):
    disease = frame["primary_disease"]
    if disease.isna().any() or frame["depmap_id"].duplicated().any():
        raise ValueError("Missing or duplicate model")
    is_aml = disease.eq("Leukemia") & frame["subtype_disease"].str.contains(
        "Acute Myelogenous Leukemia", case=False, na=False)
    return np.select([is_aml,disease.isin(["Unknown","Non-Cancerous"]),
                      disease.isin(["Leukemia","Lymphoma","Myeloma"])],
                     ["AML","excluded","other_blood"], default="non_blood")


def build_slice(input_dir: Path) -> pd.DataFrame:
    effects = pd.read_csv(input_dir / "dhodh_22Q2.csv")
    models = pd.read_csv(input_dir / "metadata_22Q2.csv")
    fields = [
        "depmap_id", "cell_line_name", "stripped_cell_line_name", "lineage",
        "primary_disease", "subtype_disease",
    ]
    frame = effects.merge(models[fields], on="depmap_id", how="left", validate="one_to_one")
    frame["comparison_group"] = groups_for(frame)
    columns = [
        "depmap_id", "cell_line_name", "gene", "gene_name", "entrez_id",
        "dependency", "comparison_group", "lineage", "primary_disease",
        "subtype_disease",
    ]
    return frame[columns].sort_values("depmap_id").reset_index(drop=True)


def bootstrap_median_difference(a: np.ndarray, b: np.ndarray) -> list[float]:
    rng = np.random.default_rng(SEED)
    values = np.empty(10_000)
    for index in range(values.size):
        values[index] = np.median(rng.choice(a, len(a), replace=True)) - np.median(
            rng.choice(b, len(b), replace=True)
        )
    return [float(x) for x in np.quantile(values, [0.025, 0.975])]


def analyse(frame: pd.DataFrame) -> tuple[dict, pd.DataFrame]:
    order = ["AML", "other_blood", "non_blood"]
    rows = []
    for group in order:
        values = frame.loc[frame["comparison_group"].eq(group), "dependency"].dropna()
        rows.append(
            {
                "group": group,
                "n": int(values.size),
                "mean": float(values.mean()),
                "median": float(values.median()),
                "min": float(values.min()),
                "max": float(values.max()),
                "n_below_minus_0_5": int((values < -0.5).sum()),
                "fraction_below_minus_0_5": float((values < -0.5).mean()),
                "n_at_or_below_minus_1": int((values <= -1.0).sum()),
            }
        )
    stats = pd.DataFrame(rows)
    aml = frame.loc[frame["comparison_group"].eq("AML"), "dependency"].to_numpy()
    comparisons = []
    for group in ["other_blood", "non_blood"]:
        comparator = frame.loc[frame["comparison_group"].eq(group), "dependency"].to_numpy()
        result = mannwhitneyu(aml, comparator, alternative="two-sided", method="asymptotic")
        comparisons.append(
            {
                "comparison": f"AML vs {group}",
                "n_aml": int(len(aml)),
                "n_comparator": int(len(comparator)),
                "median_difference_aml_minus_comparator": float(np.median(aml) - np.median(comparator)),
                "median_difference_bootstrap_95ci": bootstrap_median_difference(aml, comparator),
                "mann_whitney_u": float(result.statistic),
                "two_sided_p": float(result.pvalue),
                "rank_biserial_positive_means_aml_more_dependent": float(
                    1 - 2 * result.statistic / (len(aml) * len(comparator))
                ),
            }
        )
    # Holm family of two two-sided, exploratory rank comparisons.
    first, second = sorted(comparisons, key=lambda x: x["two_sided_p"])
    first["holm_p"] = min(1.0, 2 * first["two_sided_p"])
    second["holm_p"] = max(first["holm_p"],second["two_sided_p"])
    summary = {
        "schema_version": 1,
        "analysis": "DepMap 22Q2 DHODH CRISPR gene-effect comparison",
        "endpoint": "DepMap 22Q2 CRISPR gene effect as distributed by the Bioconductor depmap resource; lower values indicate greater loss-of-fitness after DHODH knockout",
        "group_definition": "AML: Leukemia with subtype containing Acute Myelogenous Leukemia. Other blood cancers: remaining Leukemia, Lymphoma and Myeloma. Non-blood: other known cancers. Unknown and Non-Cancerous excluded.",
        "screened":len(frame), "excluded":int(frame.comparison_group.eq("excluded").sum()),
        "methods":"Per cell line, two-sided Mann-Whitney U with Holm correction across two comparisons. Median difference 95% percentile bootstrap (10000 resamples, seed 20261219) is a separate estimand. -0.5 is descriptive.",
        "group_statistics": rows,
        "comparisons": comparisons,
        "interpretation": {
            "supported": "AML models had more negative DHODH gene-effect scores than non-blood models, while the other hematologic cancers had a slightly more negative median with no clear rank difference vs AML after Holm correction.",
            "not_supported": "This genetic dependency analysis does not measure inhibitor potency, compound selectivity, AML differentiation, toxicity, or clinical efficacy and does not establish AML-specific dependence.",
            "report_use": "Use as independent public-data support for the DHODH/AML target rationale, not as validation of CHEMBL4931814 or its docking pose.",
        },
        "source": {
            "release": "DepMap 22Q2",
            "experimenthub_resources": ["EH7554 crispr_22Q2", "EH7558 metadata_22Q2"],
            "experimenthub_urls": [
                "https://mghp.osn.xsede.org/bir190004-bucket01/ExperimentHub/depmap/crispr_22Q2.rda",
                "https://mghp.osn.xsede.org/bir190004-bucket01/ExperimentHub/depmap/metadata_22Q2.rda",
            ],
            "source_urls": [
                "https://ndownloader.figshare.com/files/34990036",
                "https://ndownloader.figshare.com/files/35020903",
            ],
            "downloaded_rda_md5": {
                "crispr_22Q2.rda": "77d0fae2512e705d6153221429eda397",
                "metadata_22Q2.rda": "200e3db6d96a88e9daed51bf45e6586c",
            },
            "citation_urls": [
                "https://doi.org/10.18129/B9.bioc.depmap",
                "https://depmap.org/portal/",
            ],
        },
    }
    return summary, stats


def plot(frame: pd.DataFrame, path: Path) -> None:
    groups = ["AML", "other_blood", "non_blood"]
    labels = ["AML", "Other blood cancers", "Non-blood cancers"]
    colors = ["#C62828", "#4472C4", "#9E9E9E"]
    values = [frame.loc[frame["comparison_group"].eq(x), "dependency"].to_numpy() for x in groups]
    rng = np.random.default_rng(SEED)
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":10})
    fig, ax = plt.subplots(figsize=(8.0, 4.8), dpi=300)
    boxes = ax.boxplot(values, widths=0.55, patch_artist=True, showfliers=False, medianprops={"color": "black", "linewidth": 1.4})
    for box, color in zip(boxes["boxes"], colors):
        box.set_facecolor(color)
        box.set_alpha(0.32)
        box.set_edgecolor(color)
    for index, (sample, color) in enumerate(zip(values, colors), 1):
        jitter = rng.normal(index, 0.055, len(sample))
        ax.scatter(jitter, sample, s=12 if len(sample) < 100 else 7, color=color, alpha=0.62, edgecolors="none")
    ax.axhline(-0.5, color="#555555", linestyle="--", linewidth=1.0, label="Gene effect −0.5")
    ax.axhline(-1.0, color="#222222", linestyle=":", linewidth=1.0, label="Gene effect −1.0")
    ax.set_title("DHODH CRISPR Dependency in DepMap 22Q2", fontsize=13, weight="bold", pad=12)
    ax.set_ylabel("DHODH gene effect (lower = greater dependency)")
    ax.set_xticks(range(1, 4), [f"{label}\n(n={len(sample)})" for label, sample in zip(labels, values)])
    ax.grid(axis="y", alpha=0.18)
    ax.legend(frameon=False, loc="lower right")
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", type=Path, help="Directory containing dhodh_22Q2.csv and metadata_22Q2.csv")
    parser.add_argument("--check", action="store_true", help="Verify committed outputs without rewriting them")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.input_dir:
        frame = build_slice(args.input_dir)
        if args.check:
            raise ValueError("Use --check on the saved slice without --input-dir")
        frame.to_csv(SOURCE, index=False, quoting=csv.QUOTE_MINIMAL)
        frame = pd.read_csv(SOURCE)
    else:
        frame = pd.read_csv(SOURCE)
    if not (frame.comparison_group==groups_for(frame)).all() or not frame.gene_name.eq("DHODH").all():
        raise ValueError("Group assignment or gene mismatch")
    if frame.dependency.isna().any():
        raise ValueError("Missing gene effect")
    summary, stats = analyse(frame)
    summary["artifacts"] = {
        "source_slice": "experiment/aml_public/dhodh_depmap22q2.csv",
        "source_slice_sha256": sha256(SOURCE),
        "group_statistics": "experiment/aml_public/group_statistics.csv",
        "figure": "experiment/aml_public/dhodh_dependency.png",
    }
    if args.check:
        saved = json.loads((OUT / "summary.json").read_text(encoding="utf-8"))
        pd.testing.assert_frame_equal(pd.read_csv(OUT/"group_statistics.csv"), stats)
        if saved != summary:
            raise SystemExit("summary.json differs from deterministic replay")
        print("AML public-data replay OK")
        return
    stats.to_csv(OUT / "group_statistics.csv", index=False)
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    plot(frame, OUT / "dhodh_dependency.png")
    print(json.dumps({"rows": len(frame), "aml": int((frame.comparison_group == "AML").sum())}))


if __name__ == "__main__":
    main()
