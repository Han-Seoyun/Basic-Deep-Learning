"""Reproduce the measured-activity GNINA control panel and candidate comparison.

Run from the directory containing experiment/ and skill/:
    python skill/scripts/experiment/docking_controls/run.py prepare
    # Run the printed Docker/GNINA command.
    python skill/scripts/experiment/docking_controls/run.py analyze
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
from rdkit import Chem, rdBase
from rdkit.Chem import AllChem
from rdkit.Chem import rdMolAlign
from scipy.stats import spearmanr
from sklearn.metrics import roc_auc_score

HERE = (Path(__file__).resolve().parents[4] / "experiment" / "docking_controls")
ROOT = HERE.parents[1]
EXP = ROOT / "experiment"
SEED = 20261216
N_PER_CLASS = 20


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def selected_controls() -> pd.DataFrame:
    data = pd.read_csv(EXP / "training/DHODH_split.csv")
    test = data.loc[data.split.eq("test")].copy()
    # A balanced, scaffold-diverse case-control stress panel. Selection uses measured
    # activity only and is frozen before docking; it is not prevalence representative.
    high = (test.loc[test.pIC50.ge(7)].sort_values(["pIC50", "chembl_id"], ascending=[False, True])
            .drop_duplicates("scaffold").head(N_PER_CLASS).assign(control_class="high_pIC50_ge_7"))
    low = (test.loc[test.pIC50.lt(6) & ~test.scaffold.isin(high.scaffold)]
           .sort_values(["pIC50", "chembl_id"], ascending=[True, True])
           .drop_duplicates("scaffold").head(N_PER_CLASS).assign(control_class="low_pIC50_lt_6"))
    panel = pd.concat([high, low], ignore_index=True)
    assert len(panel) == 2 * N_PER_CLASS and panel.scaffold.nunique() == len(panel)
    assert panel.chembl_id.is_unique
    return panel


def embed(smiles: str, name: str) -> Chem.Mol | None:
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return None
    mol = Chem.AddHs(mol)
    params = AllChem.ETKDGv3()
    params.randomSeed = SEED
    params.useRandomCoords = False
    if AllChem.EmbedMolecule(mol, params) != 0:
        params.useRandomCoords = True
        if AllChem.EmbedMolecule(mol, params) != 0:
            return None
    if AllChem.MMFFHasAllMoleculeParams(mol):
        AllChem.MMFFOptimizeMolecule(mol, maxIters=1000)
    else:
        AllChem.UFFOptimizeMolecule(mol, maxIters=1000)
    mol.SetProp("_Name", name)
    return mol


def prepare() -> None:
    HERE.mkdir(parents=True, exist_ok=True)
    panel = selected_controls()
    panel.to_csv(HERE / "control_panel.csv", index=False)
    # RDKit's Windows SDWriter cannot open every non-ASCII path. Write to an
    # ASCII temporary path and then copy the completed file atomically.
    temporary_sdf = Path(tempfile.gettempdir()) / "dhodh_docking_control_input.sdf"
    writer = Chem.SDWriter(str(temporary_sdf))
    failures = []
    for row in panel.itertuples():
        mol = embed(row.canonical_smiles, row.chembl_id)
        if mol is None:
            failures.append(row.chembl_id)
            continue
        mol.SetProp("measured_pIC50", f"{row.pIC50:.12g}")
        mol.SetProp("control_class", row.control_class)
        writer.write(mol)
    writer.close()
    shutil.copyfile(temporary_sdf, HERE / "control_input.sdf")
    temporary_sdf.unlink()
    if failures:
        raise RuntimeError(f"3D preparation failed: {failures}")
    source_rec = EXP / "expanded_screen/inputs/receptor/complex_H_review.pdb"
    source_ref = EXP / "expanded_screen/inputs/receptor/reference_B5O.sdf"
    shutil.copyfile(source_rec, HERE / "complex_H_review.pdb")
    shutil.copyfile(source_ref, HERE / "reference_B5O.sdf")
    # The original three-seed redocking evidence is frozen in this experiment.
    # It is intentionally never refreshed from an external project directory.
    redock_target = HERE / "redocking_source"
    for seed in (17, 29, 43):
        for suffix in ("sdf", "log"):
            frozen = redock_target / f"B5O_seed_{seed}.{suffix}"
            if not frozen.is_file():
                raise FileNotFoundError(f"Frozen redocking evidence missing: {frozen.relative_to(ROOT)}")
    metadata = {
        "selection": "held-out scaffold test; 20 unique-scaffold pIC50 >= 7 and 20 unique-scaffold pIC50 < 6",
        "selection_is_prevalence_representative": False,
        "seed": SEED,
        "rdkit": rdBase.rdkitVersion,
        "python": platform.python_version(),
        "input_sha256": digest(HERE / "control_input.sdf"),
        "receptor_sha256": digest(HERE / "complex_H_review.pdb"),
        "reference_ligand_sha256": digest(HERE / "reference_B5O.sdf"),
        "gnina_image": "gnina/gnina@sha256:9da3dc61eef272cecb60798933a9a977d028c47024845fdf1f05a941ce5e25a2",
        "gnina": {"seed": SEED, "exhaustiveness": 8, "num_modes": 3,
                  "autobox_ligand": "reference_B5O.sdf", "autobox_add_A": 4},
    }
    (HERE / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf8")
    print("Prepared", len(panel), "measured controls")
    print("Run Docker using docker_gnina.ps1, then run: python skill/scripts/experiment/docking_controls/run.py analyze")


def load_best_poses(path: Path) -> tuple[pd.DataFrame, dict[str, Chem.Mol]]:
    rows, poses = [], {}
    with path.open("rb") as stream:
        for mol in Chem.ForwardSDMolSupplier(stream, removeHs=False):
            if mol is None:
                continue
            name = mol.GetProp("_Name")
            score = float(mol.GetProp("CNNscore"))
            if name not in poses or score > rows[[x["id"] for x in rows].index(name)]["CNNscore"]:
                poses[name] = mol
                rows = [x for x in rows if x["id"] != name]
                rows.append({"id": name, "CNNscore": score,
                             "CNNaffinity": float(mol.GetProp("CNNaffinity")),
                             "minimizedAffinity": float(mol.GetProp("minimizedAffinity"))})
    return pd.DataFrame(rows), poses


def interaction_fingerprints(poses: dict[str, Chem.Mol]) -> dict:
    input_path = HERE / "candidate_poses.sdf"
    temporary = Path(tempfile.gettempdir()) / "dhodh_candidate_poses.sdf"
    writer = Chem.SDWriter(str(temporary))
    for name, pose in poses.items():
        pose.SetProp("_Name", name)
        writer.write(pose)
    writer.close()
    shutil.copyfile(temporary, input_path)
    temporary.unlink()
    configured = os.environ.get("DHODH_PROLIF_PYTHON", "").strip()
    executable = Path(configured) if configured else Path(sys.executable)
    if not executable.is_file():
        raise RuntimeError("Set DHODH_PROLIF_PYTHON to a Python environment containing ProLIF 2.2.3")
    subprocess.run([str(executable), str(Path(__file__).with_name("prolif_analysis.py"))], check=True)
    return json.loads((HERE / "prolif_metadata.json").read_text())


def pose_diagnostics(poses: dict[str, Chem.Mol]) -> tuple[pd.DataFrame, list[str]]:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research_analysis"))
    from local_runtime import prepend_vendor
    prepend_vendor("posebusters_deps")
    from posebusters import PoseBusters
    receptor = Chem.MolFromPDBBlock((HERE / "complex_H_review.pdb").read_text(),
                                    sanitize=False, removeHs=False)
    if receptor is None:
        raise RuntimeError("PoseBusters receptor parsing failed")
    bust = PoseBusters(config="dock", max_workers=0)
    frames = []
    for name, pose in poses.items():
        frame = bust.bust(mol_pred=pose, mol_cond=receptor, full_report=True)
        frame.insert(0, "id", name)
        frames.append(frame)
    result = pd.concat(frames, ignore_index=True)
    checks = json.loads((EXP / "expanded_screen/outputs/replay_summary.json").read_text())["pose_qc"]["checks"]
    missing = sorted(set(checks) - set(result))
    if missing:
        raise RuntimeError(f"Missing PoseBusters checks: {missing}")
    return result, checks


def analyze() -> None:
    output = HERE / "control_poses.sdf"
    if not output.is_file():
        raise FileNotFoundError("Run docker_gnina.ps1 first")
    scores, poses = load_best_poses(output)
    panel = pd.read_csv(HERE / "control_panel.csv")
    joined = panel.merge(scores, left_on="chembl_id", right_on="id", validate="one_to_one")
    if len(joined) != len(panel):
        raise RuntimeError("GNINA output is incomplete")
    joined.to_csv(HERE / "control_scores.csv", index=False)
    y = joined.control_class.eq("high_pIC50_ge_7").astype(int)
    metrics = {}
    for score in ["CNNscore", "CNNaffinity", "minimizedAffinity"]:
        direction = -1 if score == "minimizedAffinity" else 1
        rho, pvalue = spearmanr(joined.pIC50, direction * joined[score])
        metrics[score] = {"spearman_rho": float(rho), "spearman_p": float(pvalue),
                          "case_control_auroc": float(roc_auc_score(y, direction * joined[score]))}
    # Candidate and model-choice alternative use existing enlarged-screen poses.
    candidates = {"CHEMBL4931814_s1", "CHEMBL5952135_s1"}
    with (EXP / "gnina_screen/all_verified_states.sdf").open("rb") as stream:
        for mol in Chem.ForwardSDMolSupplier(stream, removeHs=False):
            if mol is not None and mol.GetProp("_Name") in candidates:
                poses[mol.GetProp("_Name")] = mol
                candidates.remove(mol.GetProp("_Name"))
            if not candidates:
                break
    with (HERE / "reference_B5O.sdf").open("rb") as stream:
        ref = next((m for m in Chem.ForwardSDMolSupplier(stream, removeHs=False) if m), None)
    if ref is None or candidates:
        raise RuntimeError(f"Missing candidate poses or reference: {sorted(candidates)}")
    ref.SetProp("_Name", "B5O_crystal")
    poses["B5O_crystal"] = ref
    wanted = {"CHEMBL4931814_s1", "CHEMBL5952135_s1", "B5O_crystal"}
    diagnostic_poses = {k: v for k, v in poses.items() if k != "B5O_crystal"}
    diagnostics_path = HERE / "posebusters_controls_candidates.csv"
    checks = json.loads((EXP / "expanded_screen/outputs/replay_summary.json").read_text())["pose_qc"]["checks"]
    if diagnostics_path.is_file():
        diagnostics = pd.read_csv(diagnostics_path)
        if set(diagnostics.id) != set(diagnostic_poses):
            diagnostics, checks = pose_diagnostics(diagnostic_poses)
    else:
        diagnostics, checks = pose_diagnostics(diagnostic_poses)
    diagnostics["all_22_pass"] = diagnostics[checks].fillna(False).all(axis=1)
    diagnostics.to_csv(diagnostics_path, index=False)
    prolif_meta = interaction_fingerprints({k: v for k, v in poses.items() if k in wanted})
    # Recompute in-place, symmetry-corrected heavy-atom RMSD from the frozen SDFs.
    redock_dir = HERE / "redocking_source"
    redock = []
    crystal = Chem.RemoveHs(ref)
    for seed in (17, 29, 43):
        log = redock_dir / f"B5O_seed_{seed}.log"
        with (redock_dir / f"B5O_seed_{seed}.sdf").open("rb") as stream:
            pose = next((m for m in Chem.ForwardSDMolSupplier(stream, removeHs=False) if m), None)
        if pose is None:
            raise RuntimeError(f"Unreadable redocking pose for seed {seed}")
        rmsd = rdMolAlign.CalcRMS(Chem.RemoveHs(pose), crystal, maxMatches=1_000_000)
        redock.append({"seed": seed, "symmetry_corrected_RMSD_A": rmsd, "log_sha256": digest(log)})
    pd.DataFrame(redock).to_csv(HERE / "b5o_redocking.csv", index=False)
    summary = {
        "scope": "balanced measured-activity, unique-scaffold held-out stress panel; not prevalence representative",
        "n": len(joined), "high_n": int(y.sum()), "low_n": int((1-y).sum()),
        "metrics": metrics, "prolif": prolif_meta, "candidate_ids": sorted(wanted),
        "posebusters": {"version": "6.2.2", "n": len(diagnostics), "checks": checks,
                         "all_22_pass_n": int(diagnostics.all_22_pass.sum())},
        "redocking": {"n": 3, "all_below_2A": all(x["symmetry_corrected_RMSD_A"] < 2 for x in redock),
                      "rmsd_A": [x["symmetry_corrected_RMSD_A"] for x in redock]},
        "limits": ["case-control AUROC is conditional on deliberately selected pIC50 extremes",
                   "GNINA scores are computational estimates and are not measured binding affinities",
                   "ProLIF contacts exclude retained cofactors and depend on protonation and pose"],
    }
    (HERE / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "analyze"])
    args = parser.parse_args()
    {"prepare": prepare, "analyze": analyze}[args.action]()
