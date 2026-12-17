"""Run the candidate/reference interaction fingerprints in a ProLIF environment."""
from pathlib import Path
import json
import pandas as pd
from rdkit import Chem
import prolif as plf

HERE = (Path(__file__).resolve().parents[4] / "experiment" / "docking_controls")
block = (HERE / "complex_H_review.pdb").read_text()
protein_block = "\n".join(x for x in block.splitlines() if x.startswith(("ATOM  ", "TER   ", "END   "))) + "\n"
protein_mol = Chem.MolFromPDBBlock(protein_block, removeHs=False, sanitize=True)
if protein_mol is None:
    raise RuntimeError("Protein parsing failed")
names, ligands = [], []
with (HERE / "candidate_poses.sdf").open("rb") as stream:
    for mol in Chem.ForwardSDMolSupplier(stream, removeHs=False):
        if mol is None:
            continue
        names.append(mol.GetProp("_Name"))
        ligands.append(plf.Molecule.from_rdkit(mol))
fp = plf.Fingerprint(count=True).run_from_iterable(
    ligands, plf.Molecule.from_rdkit(protein_mol), n_jobs=1, progress=False)
matrix = fp.to_dataframe()
matrix.index = names
matrix.to_csv(HERE / "candidate_interaction_fingerprint.csv")
events = []
for index, interactions in fp.ifp.items():
    for (_, protres), types in interactions.items():
        for interaction, records in types.items():
            for record in records:
                events.append({"id": names[index], "protein_residue": str(protres),
                               "interaction": interaction, "distance_A": record.get("distance")})
pd.DataFrame(events).to_csv(HERE / "candidate_interactions.csv", index=False)
metadata = {"tool": "ProLIF", "version": plf.__version__, "protein": "ATOM records only",
            "ids": names, "interpretation": "exploratory contacts; cofactors excluded from parser"}
(HERE / "prolif_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf8")
