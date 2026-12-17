"""Independently check recorded statistics and compare a fresh offline render."""
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import prepare_analysis


ROOT = Path(__file__).resolve().parents[2]


def require(ok, label):
    if not ok:
        raise ValueError("Chart verification failed: " + label)


def check():
    folder = ROOT / "experiment/figures/dhodh"
    research = ROOT / "experiment/research_analysis"

    def read(name):
        return json.loads((research / (name + ".json")).read_text(encoding="utf-8-sig"))

    index = json.loads((folder / "index.json").read_text(encoding="utf-8"))
    summary = index["summary"]
    baseline = read("baseline_metrics")
    metrics = [baseline["gnn_mean"], baseline["ecfp_extratrees"],
               read("chemberta_metrics")["metrics"]["test"], read("chemprop_metrics")]
    for name, metric in zip(["GNN","ExtraTrees","ChemBERTa + Ridge","Chemprop"], metrics):
        require(metric["n"] == 253 and math.isclose(
            metric["rmse"], summary["models"][name], abs_tol=1e-6), name)
    fronts = read("pareto_scenarios")["front_counts"]
    names = ["activity", "activity_docking", "activity_admet", "activity_docking_admet"]
    require(summary["fronts"] == [fronts[n] for n in names], "Pareto counts")
    require(fronts["full_objective_front_with_domain_and_agreement"] == 1
                    and summary["pose_pass_count"] == 2208, "Selection or QC changed")
    if not Path("C:/Windows/Fonts/malgun.ttf").is_file():
        require(prepare_analysis.digest("experiment/figures/dhodh/index.json") ==
                prepare_analysis.KO_INDEX_SHA256, "unregistered chart index")
        prepare_analysis.validate_frozen_evidence()
        require(len(index["selected_figures"])==4, "missing chart")
        for item in index["inputs"]+index["selected_figures"]:
            require(prepare_analysis.digest(item["path"])==item["sha256"],item["path"])
        print("PASS: source counts and frozen PNG hashes. Chart re-render unavailable (Malgun).")
        return
    import figures
    with TemporaryDirectory() as tmp:
        # Keep relative manifest paths stable while writing to temporary storage.
        original_stamp = figures.stamp
        def local_stamp(path):
            if path.parent != Path(tmp):
                return original_stamp(path)
            return dict(path=(folder / path.name).relative_to(figures.ROOT).as_posix(),
                        sha256=figures.hashlib.sha256(path.read_bytes()).hexdigest())
        figures.OUT = Path(tmp)
        figures.stamp = local_stamp
        try:
            figures.main()
            if prepare_analysis.digest("experiment/figures/dhodh/index.json") == prepare_analysis.EN_INDEX_SHA256:
                prepare_analysis.validate_frozen_evidence()
                rendered = (Path(tmp) / "index.json").read_bytes()
                require(figures.hashlib.sha256(rendered).hexdigest() ==
                                prepare_analysis.KO_INDEX_SHA256, "Korean chart verification failed")
                print("PASS: archived English figures and deterministic Korean rendering")
                return
            for path in Path(tmp).iterdir():
                require((folder / path.name).read_bytes() == path.read_bytes(), path.name)
        finally:
            figures.OUT = folder
            figures.stamp = original_stamp
    print("PASS: 4 RMSEs, 4 Pareto sets, selection, pose QC, 4 PNGs and index.json")


if __name__ == "__main__":
    check()
