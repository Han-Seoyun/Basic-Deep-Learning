"""Create the registered 300 dpi docking-control figure from saved CSV outputs."""
from pathlib import Path
import hashlib
import json
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = (Path(__file__).resolve().parents[4] / "experiment" / "docking_controls")
scores = pd.read_csv(HERE / "control_scores.csv")
events = pd.read_csv(HERE / "candidate_interactions.csv")
summary = json.loads((HERE / "summary.json").read_text())

plt.rcParams.update({"font.family": "Malgun Gothic", "font.size": 10,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "savefig.dpi": 300})
fig, axes = plt.subplots(1, 2, figsize=(10.8, 4.8))
fig.subplots_adjust(left=.08, right=.98, bottom=.18, top=.73, wspace=.32)
fig.suptitle("실측 활성 대조군의 GNINA 평가와 후보 상호작용", x=.04, y=.96,
             ha="left", fontsize=17, weight="bold")
fig.text(.04, .83, "Scaffold test에서 선택한 pIC50 ≥ 7 및 pIC50 < 6 대조군 각 20개를 같은 조건으로 docking했다.",
         fontsize=10.5)

ax = axes[0]
groups = [("low_pIC50_lt_6", "pIC50 < 6", "#7A8CA5"),
          ("high_pIC50_ge_7", "pIC50 ≥ 7", "#08766B")]
rng = np.random.default_rng(20261216)
for index, (key, label, color) in enumerate(groups):
    values = scores.loc[scores.control_class.eq(key), "CNNaffinity"].to_numpy()
    ax.scatter(index + rng.uniform(-.10, .10, len(values)), values, s=26, alpha=.82,
               color=color, edgecolor="white", linewidth=.35)
    ax.plot([index-.18, index+.18], [np.median(values)]*2, color="#17304B", lw=2.2)
ax.set_title("A   CNNaffinity의 실측 활성 구분", loc="left", fontsize=12, weight="bold")
ax.set_xticks([0, 1], [x[1] for x in groups])
ax.set_ylabel("CNNaffinity")
ax.grid(axis="y", color="#E1E7EB")
ax.set_axisbelow(True)
auc = summary["metrics"]["CNNaffinity"]["case_control_auroc"]
rho = summary["metrics"]["CNNaffinity"]["spearman_rho"]
ax.text(.02, .96, f"AUROC {auc:.3f}  ·  Spearman ρ {rho:.3f}", transform=ax.transAxes,
        va="top", color="#17304B", weight="bold")

ax = axes[1]
order = ["B5O_crystal", "CHEMBL4931814_s1", "CHEMBL5952135_s1"]
labels = ["B5O crystal", "CHEMBL4931814", "CHEMBL5952135"]
types = ["HBAcceptor", "Anionic", "Hydrophobic", "VdWContact"]
palette = ["#3575A8", "#C05B36", "#08766B", "#9AA7B3"]
counts = events.groupby(["id", "interaction"]).size().unstack(fill_value=0).reindex(order, fill_value=0)
bottom = np.zeros(len(order))
for interaction, color in zip(types, palette):
    values = counts.get(interaction, pd.Series(0, index=order)).to_numpy()
    ax.bar(np.arange(len(order)), values, bottom=bottom, color=color, label=interaction, width=.66)
    bottom += values
ax.set_title("B   ProLIF contact fingerprint", loc="left", fontsize=12, weight="bold")
ax.set_xticks(np.arange(len(order)), labels, rotation=18, ha="right")
ax.set_ylabel("검출 contact 수")
ax.grid(axis="y", color="#E1E7EB")
ax.set_axisbelow(True)
ax.legend(frameon=False, fontsize=8, ncol=2, loc="upper right")

fig.text(.04, .035, "대조군은 극단값을 의도적으로 균형 추출한 stress panel이다. ProLIF는 protein ATOM record만 사용해 FMN·ORO contact를 제외한다.",
         fontsize=8.5, color="#53677C")
fig.savefig(HERE / "docking_controls.png")
plt.close(fig)

artifacts = []
for path in sorted(HERE.rglob("*")):
    if (not path.is_file() or "__pycache__" in path.parts or
            path.name == "artifact_manifest.json"):
        continue
    with path.open("rb") as stream:
        sha256 = hashlib.file_digest(stream, "sha256").hexdigest()
    artifacts.append({"path": path.relative_to(HERE).as_posix(),
                      "size_bytes": path.stat().st_size, "sha256": sha256})
(HERE / "artifact_manifest.json").write_text(
    json.dumps({"schema_version": 1, "files": artifacts}, indent=2), encoding="utf8")
