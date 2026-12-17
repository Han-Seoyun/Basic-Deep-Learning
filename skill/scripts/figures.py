"""Rebuild the DHODH evidence plates from frozen predictions, offline."""
import hashlib
import json
from pathlib import Path

import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
import numpy as np
import pandas as pd
from rdkit import Chem
from rdkit.Chem import Draw, Descriptors, rdMolDescriptors

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "experiment/figures/dhodh"
BLUE, TEAL, RED, INK = "#2979AD", "#00796B", "#BC482B", "#152F47"
MODELS = ["GNN", "ExtraTrees", "ChemBERTa + Ridge", "Chemprop"]
PRED = ["gnn_mean", "ecfp_extratrees", "chemberta_pred_pIC50", "chemprop_pred_pIC50"]
ACT, TREE, SIM = "gnn_pIC50_mean", "ecfp_extratrees_pIC50", "nearest_train_tanimoto"
DOCK, SOL = "best_CNNaffinity", "Solubility_AqSolDB"
RISK = ["AMES", "hERG", "DILI"]
KOREAN_FONT_PATH = Path("C:/Windows/Fonts/malgun.ttf")
require_font = KOREAN_FONT_PATH.is_file()
if not require_font:
    raise RuntimeError("Korean chart font is missing: C:/Windows/Fonts/malgun.ttf")
KOREAN_FONT = font_manager.FontProperties(fname=KOREAN_FONT_PATH).get_name()
font_manager.fontManager.addfont(KOREAN_FONT_PATH)
mpl.rcdefaults()
mpl.rcParams.update({"font.family": KOREAN_FONT, "font.size": 11, "text.color": INK,
                     "axes.labelcolor": INK, "axes.edgecolor": "#B3C3D0", "axes.spines.top": False,
                     "axes.spines.right": False, "axes.axisbelow": True, "grid.color": "#E0E8EF",
                     "xtick.color": INK, "ytick.color": INK, "savefig.dpi": 300})


def stamp(path):
    return dict(path=path.relative_to(ROOT).as_posix(), sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def plate(title, subtitle):
    fig = plt.figure(figsize=(10, 4.5))
    fig.suptitle(title, x=.035, y=.975, ha="left", fontsize=18, weight="bold")
    fig.text(.035, .843, subtitle, fontsize=11)
    return fig


def save(fig, name, description):
    path = OUT / (name + ".png")
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    return dict(**stamp(path), description=description)


def models(test, summary):
    require(len(test) == 253 and test.split.eq("test").all(), "Unexpected test split")
    fig = plate("Scaffold holdout에서 평가한 DHODH 활성 예측",
                "각 패널은 동일한 253개 화합물입니다. 점선은 완전 일치를 뜻하며 RMSE가 낮을수록 좋습니다.")
    axes = fig.subplots(1, 4, sharex=True, sharey=True)
    fig.subplots_adjust(left=.08, right=.98, bottom=.17, top=.67, wspace=.09)
    summary["models"] = {}
    for ax, name, col in zip(axes, MODELS, PRED):
        error = np.sqrt(np.mean((test[col] - test.pIC50) ** 2))
        summary["models"][name] = float(error)
        ax.set(xlim=(3.5, 10.5), ylim=(3.5, 10.5), xticks=[4, 6, 8, 10], yticks=[4, 6, 8, 10])
        ax.set_box_aspect(1)
        ax.grid()
        ax.scatter(test.pIC50, test[col], s=13, alpha=.48, color=BLUE, linewidths=0)
        ax.plot([3.5, 10.5], [3.5, 10.5], "--", lw=1.3, color=RED)
        ax.set_title(f"{name}\nRMSE {error:.3f}", fontsize=11, weight="bold")
    axes[0].set_ylabel("예측 pIC50")
    fig.text(.53, .072, "측정 pIC50", ha="center", fontsize=12)
    return save(fig, "01_models", "Scaffold holdout의 측정값과 모델별 예측값. RMSE는 index.summary.models에 기록.")


def selection(d, summary):
    counts = []
    for name, cols in [("activity", [ACT]), ("activity_docking", [ACT, DOCK]),
                       ("activity_admet", [ACT, SOL, *RISK]),
                       ("activity_docking_admet", [ACT, DOCK, SOL, *RISK])]:
        x = d[cols].to_numpy() * [-1 if col in RISK else 1 for col in cols]
        front = np.array([not ((x >= row).all(1) & (x > row).any(1)).any() for row in x])
        require(np.array_equal(front, d["front_" + name]), name)
        counts.append(int(front.sum()))
    gate = (d[SIM] >= .4) & ((d[ACT] - d[TREE]).abs() <= 1.5)
    require(gate.equals(d.domain_and_agreement), "Agreement flags")
    ids = d.index[front & gate]
    require(list(ids) == ["CHEMBL4931814"], "Priority changed. Review the handoff.")
    summary.update(candidate=ids[0], fronts=counts, eligible=int(gate.sum()))
    fig = plate("선별 목적 조합에 따른 후보군 변화",
                "각 비교는 2,507개 모화합물에서 시작하며 네 가지 조건별로 Pareto set을 계산했다.")
    ax = fig.add_axes([.245, .19, .265, .50])
    ax.barh(range(4), counts, color=[BLUE]*3+[TEAL], height=.55)
    ax.set_yticks(range(4), ["활성", "활성 + docking", "활성 + ADMET", "6개 목적 전체"])
    ax.invert_yaxis()
    ax.set(xlim=(0, 540), xticks=[0, 200, 400], xlabel="비지배 화합물 수")
    ax.grid(axis="x")
    for i, count in enumerate(counts):
        ax.text(count+10, i, str(count), va="center", weight="bold")
    ax = fig.add_axes([.62, .19, .35, .50])
    subset = d.loc[front]
    ax.scatter(subset[SIM], subset[ACT], s=17, color=BLUE, alpha=.45, linewidths=0)
    ax.axvline(.4, color=RED, ls="--")
    row = d.loc[ids[0]]
    ax.scatter(row[SIM], row[ACT], s=72, color=TEAL, marker="D")
    ax.annotate(ids[0], (row[SIM], row[ACT]), xytext=(.81, .84), textcoords="axes fraction",
                ha="right", color=TEAL, weight="bold", arrowprops=dict(arrowstyle="->", color=TEAL))
    ax.set(xlim=(0, .48), xlabel="최근접 학습 화합물 Tanimoto", ylabel="GNN pIC50")
    ax.grid()
    ax.set_title("6개 목적 집합  •  유사도 기준 0.40", fontsize=11)
    return save(fig, "02_selection", "조건별 Pareto set 크기와 6개 목적을 적용한 집합의 Tanimoto similarity. GNN–ExtraTrees 차이 ≤1.5, 유사도 ≥0.40인 탐색 기준.")


def compare(d, summary):
    ids = [summary["candidate"], *d.sort_values(["best_CNNscore", "id"], ascending=[False, True]).head(5).index]
    rows = d.loc[ids, [ACT, TREE, PRED[2], "best_CNNscore", DOCK, SIM, "pose_pass"]]
    summary["comparisons"] = rows.reset_index().to_dict("records")
    fig = plate("화합물별 모델 예측과 docking pose 검사",
                "우선순위 화합물을 먼저 표시하고 GNINA CNNscore 내림차순 비교 화합물 5개를 이어 표시했습니다.")
    ax = fig.add_axes([.18, .17, .35, .49])
    ax.set_yticks(range(6), ids)
    ax.set(ylim=(5.5, -.5), xlabel="예측 pIC50")
    ax.grid(axis="x")
    ax.axhspan(-.5, .5, color="#FFF1C9")
    vals = rows.iloc[:, :3]
    ax.hlines(range(6), vals.min(axis=1), vals.max(axis=1), color="#93AABB", lw=2, zorder=1)
    for col, label, color, symbol in zip(vals, ["GNN", "ExtraTrees", "ChemBERTa + Ridge"], [BLUE, RED, TEAL], "os^"):
        ax.scatter(vals[col], range(6), color=color, marker=symbol, s=52, label=label, edgecolor="white", lw=.6)
    ax.legend(loc="lower left", bbox_to_anchor=(-.44, 1.05), ncol=3, frameon=False, fontsize=10, handletextpad=.2, columnspacing=.7)
    table = fig.add_axes([.56, .17, .42, .49])
    table.axis("off")
    table.set(xlim=(0, 4), ylim=(5.5, -.5))
    for j, label in enumerate(["CNNscore", "CNNaffinity", "Tanimoto", "Pose QC"]):
        table.text(j+.5, -.88, label, ha="center", weight="bold", fontsize=10)
    for i, values in enumerate(rows.iloc[:, 3:].values):
        table.axhspan(i-.5, i+.5, color="#FFF1C9" if not i else ("#EFF5F9" if i%2 else "white"))
        for j, val in enumerate(values):
            table.text(j+.5, i, f"{val:.3f}" if j<3 else ("통과" if val else "실패"), ha="center", va="center")
    return save(fig, "03_candidates", "세 활성 예측, 두 GNINA 점수, 가장 가까운 학습 화합물과의 Tanimoto similarity 및 대표 pose별 22개 검사. index.summary.comparisons 참조.")


def structure(d, summary):
    row = d.loc[summary["candidate"]]
    mol = Chem.MolFromSmiles(row.canonical_smiles)
    require(mol is not None, "Invalid structure")
    props = {"분자식": rdMolDescriptors.CalcMolFormula(mol), "분자량 (Da)": f"{Descriptors.MolWt(mol):.2f}",
             "계산 logP": f"{Descriptors.MolLogP(mol):.2f}", "TPSA (Å²)": f"{Descriptors.TPSA(mol):.2f}"}
    scores = {name: f"{row[col]:.3f}" for name, col in zip(["예측 logS", "Ames", "hERG", "DILI"], [SOL, *RISK])}
    summary.update(smiles=row.canonical_smiles, descriptors=props, admet=scores)
    fig = plate(f"{row.name}   |   구조와 예측 특성",
                "ChEMBL에서 선별한 탐색적 DHODH 우선순위입니다. ADMET 점수는 안전성이나 효능을 입증하지 않습니다.")
    ax = fig.add_axes([.02, .10, .46, .66])
    ax.imshow(Draw.MolToImage(mol, size=(1350, 855)))
    ax.axis("off")
    ax = fig.add_axes([.51, .08, .45, .69])
    ax.axis("off")
    for i, (key, value) in enumerate({**props, **scores}.items()):
        y = .94-i*.12
        ax.axhspan(y-.061, y+.061, color=("#EFF5F9" if i<4 else "#E5F4F0") if i%2==0 else "white")
        ax.text(.04, y, key, va="center", transform=ax.transAxes)
        ax.text(.95, y, value, va="center", ha="right", weight="bold", transform=ax.transAxes)
    ax.set_ylim(0, 1)
    return save(fig, "04_structure", "RDKit 모화합물 구조와 분자 특성, 예측 logS 및 독성 점수. index.summary 참조.")


def main():
    OUT.mkdir(exist_ok=True, parents=True)
    inputs = [stamp(Path(__file__).resolve())]

    def read(name, key="id"):
        path = ROOT / "experiment" / name
        inputs.append(stamp(path))
        frame = pd.read_csv(path).set_index(key).sort_index()
        require(frame.index.is_unique and not frame.index.hasnans, name)
        return frame

    test = read("research_analysis/test_similarity_error_diagnostics.csv", "chembl_id")
    d = read("research_analysis/pareto_scenarios.csv")
    three = read("research_analysis/candidate_three_models.csv")
    base = read("integrity_20261213/parent_scores_valid.csv")
    pose = read("research_analysis/posebusters_representatives.csv", "state_id")
    pd.testing.assert_frame_equal(d[base.columns], base)
    pd.testing.assert_frame_equal(d[three.columns[:-2]], three.iloc[:, :-2])
    d[PRED[2]] = three[PRED[2]]
    for frame in (test[["pIC50", *PRED]], d[[ACT, TREE, SIM, SOL, DOCK, *RISK, PRED[2], "best_CNNscore"]]):
        require(np.isfinite(frame.to_numpy()).all(), "Nonfinite values")
    require(len(d) == len(pose) == 2507 and set(d.best_state_id) == set(pose.index), "Pose coverage")
    checks = pose.loc[:, "mol_pred_loaded":"volume_overlap_with_waters"]
    require(checks.shape[1] == 22 and checks.dtypes.eq(bool).all(), "Pose check schema")
    d["pose_pass"] = d.best_state_id.map(checks.all(axis=1))
    summary = dict(pose_pass_count=int(d.pose_pass.sum()), pose_checks=list(checks))
    figures = [fn(frame, summary) for fn, frame in [(models, test), (selection, d), (compare, d), (structure, d)]]
    index = dict(inputs=inputs, selected_figures=figures, summary=summary)
    (OUT / "index.json").write_bytes((json.dumps(index, indent=2, ensure_ascii=False)+"\n").encode())
    print(summary["models"], summary["fronts"], summary["candidate"], summary["pose_pass_count"])


if __name__ == "__main__":
    main()
