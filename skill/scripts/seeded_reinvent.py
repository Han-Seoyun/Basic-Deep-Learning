"""Run REINVENT4 Mol2Mol with the selected parent, or audit its frozen output."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from rdkit import Chem, DataStructs, rdBase
from rdkit.Chem import rdFingerprintGenerator
from rdkit.Chem.Scaffolds import MurckoScaffold

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiment"
OUT = EXP / "generated/seeded"
SEED = 20261215
N = 512
MODEL = "pubchem_ecfp4_with_count_with_rank_reinvent4_dict_voc.prior"
URL = "https://zenodo.org/records/20701824/files/" + MODEL


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def selected():
    candidates = [r for r in rows(EXP / "research_analysis/pareto_scenarios.csv")
                  if r["front_activity_docking_admet"] == r["domain_and_agreement"] == "True"]
    if len(candidates) != 1 or candidates[0]["id"] != "CHEMBL4931814":
        raise ValueError("Review changed candidate before generating")
    return candidates[0]["canonical_smiles"]


def write_json(path, data):
    path.write_bytes((json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode())


def generate(folder, prior):
    from importlib.metadata import version
    if hashlib.sha256(prior.read_bytes()).hexdigest() != "3bdf03adb4e77f21a1d344adcb8b2e18f06004cf9b9f276e412c5a7c4468ea31":
        raise ValueError("Zenodo model checksum mismatch")
    (folder / "parent.smi").write_bytes((selected()+"\n").encode())
    config = dict(run_type="sampling", device="cpu", parameters=dict(
        model_file="mol2mol.prior", smiles_file="parent.smi", output_file="raw.csv",
        sample_strategy="multinomial", temperature=1.0, num_smiles=N, unique_molecules=False,
        randomize_smiles=False, isomeric_smiles=True))
    write_json(folder / "sampling.json", config)
    import shutil
    shutil.copyfile(prior, folder / "mol2mol.prior")
    cmd = [sys.executable, "-c", "from reinvent.Reinvent import main_script;main_script()",
           "-s", str(SEED), "-l", "sampling.log", "sampling.json"]
    subprocess.run(cmd, cwd=folder, check=True, env=dict(os.environ, OMP_NUM_THREADS="2",
                   MKL_NUM_THREADS="2", PYTHONUTF8="1", PYTHONHASHSEED=str(SEED)))
    write_json(folder / "environment.json", dict(reinvent=version("reinvent"), scipy=version("scipy"),
        python=sys.version.split()[0], torch=version("torch"), rdkit=rdBase.rdkitVersion,
        device="cpu", threads=2, seed=SEED, url=URL, sha256=hashlib.sha256(prior.read_bytes()).hexdigest()))


def summarize(folder):
    parent = selected()
    if (folder / "parent.smi").read_text().strip() != parent:
        raise ValueError("Input parent changed")
    raw = rows(folder / "raw.csv")
    if len(raw) != N:
        raise ValueError(f"Unexpected sample count {len(raw)}")
    fp = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048)
    seed = Chem.MolFromSmiles(parent)
    seed_fp = fp.GetFingerprint(seed)
    def scaffold(m):
        return MurckoScaffold.MurckoScaffoldSmiles(mol=m, includeChirality=False)
    seed_core = scaffold(seed)
    prior = {Chem.MolToSmiles(Chem.MolFromSmiles(r["smiles"])) for r in rows(EXP / "generated/generated_unique.csv")}
    valid = copies = 0
    library = {}
    for i, r in enumerate(raw, 1):
        source = Chem.MolFromSmiles(r["Input_SMILES"])
        if source is None or Chem.MolToSmiles(source, isomericSmiles=False) != Chem.MolToSmiles(seed, isomericSmiles=False):
            raise ValueError(f"Wrong Mol2Mol input at row {i}")
        m = Chem.MolFromSmiles(r["SMILES"]) if r["SMILES"] else None
        if not m or not m.GetNumAtoms():
            continue
        valid += 1
        smi = Chem.MolToSmiles(m)
        if smi == Chem.MolToSmiles(seed):
            copies += 1
            continue
        if smi in library:
            continue
        library[smi] = [i, smi, scaffold(m), f"{DataStructs.TanimotoSimilarity(seed_fp, fp.GetFingerprint(m)):.6f}", smi in prior]
    if not library:
        raise ValueError("No distinct analogues")
    with (folder / "analogues.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["first_raw_row", "smiles", "scaffold", "parent_tanimoto", "in_initial_prior"])
        writer.writerows(library.values())
    import statistics
    inputs = sorted(set(r["Input_SMILES"] for r in raw))
    write_json(folder / "summary.json", dict(method="REINVENT4 Mol2Mol, input-conditioned sampling",
        parent="CHEMBL4931814", parent_smiles=parent, model_inputs=inputs,
        seed=SEED, requested=N, returned=len(raw), valid=valid, invalid=N-valid,
        exact_parent_rows=copies, duplicate_nonparent_rows=valid-copies-len(library),
        unique_nonparent=len(library), distinct_nonempty_scaffolds=len({v[2] for v in library.values() if v[2]}),
        same_scaffold=sum(v[2] == seed_core for v in library.values()),
        median_parent_tanimoto=statistics.median(float(v[3]) for v in library.values()),
        initial_prior_overlap=sum(v[4] for v in library.values()),
        scope="Post-selection exploration only. No activity, docking, ADMET, novelty or efficacy claim. Morgan radius 2, 2048 bits, no chirality. Unique by canonical isomeric SMILES."))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prior", type=Path, help="Regenerate in isolated temporary storage")
    parser.add_argument("--save", action="store_true", help="Save first run only")
    args = parser.parse_args()
    if args.save and (not args.prior or OUT.exists()):
        parser.error("First save needs --prior and a new output folder")
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        if args.prior:
            generate(folder, args.prior.resolve())
        else:
            for name in ("parent.smi", "raw.csv"):
                (folder / name).write_bytes((OUT / name).read_bytes())
        with rdBase.BlockLogs():
            summarize(folder)
        print((folder / "summary.json").read_text(encoding="utf8"))
        if args.save:
            OUT.mkdir(parents=True)
        for name in ["raw.csv", "parent.smi", "analogues.csv", "summary.json", "environment.json", "sampling.json"]:
            if not (folder / name).exists():
                continue
            data = (folder / name).read_bytes()
            if args.save:
                (OUT / name).write_bytes(data)
            elif name != "environment.json" and data != (OUT / name).read_bytes():
                raise ValueError(f"Reproduction mismatch: {name}")


if __name__ == "__main__":
    main()
