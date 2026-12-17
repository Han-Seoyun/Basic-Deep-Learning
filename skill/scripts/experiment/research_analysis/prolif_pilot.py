from pathlib import Path
import json,traceback
import pandas as pd
from rdkit import Chem
import prolif as plf
p=(Path(__file__).resolve().parents[4] / "experiment" / "research_analysis");root=p.parents[1]
table=pd.read_csv(root/'experiment/integrity_20261213/parent_scores_valid.csv').head(5)
ids=set(table.best_state_id)
block=(root/'experiment/expanded_screen/inputs/receptor/complex_H_review.pdb').read_text()
# Protein ATOM records only; do not interpret absence of cofactor contacts as a negative result.
protein_block='\n'.join(x for x in block.splitlines() if x.startswith(('ATOM  ','TER   ','END   ')))+'\n'
protein=Chem.MolFromPDBBlock(protein_block,removeHs=False,sanitize=True)
if protein is None: raise RuntimeError('Protein RDKit parsing failed; no interaction claims produced')
protein=plf.Molecule.from_rdkit(protein)
ligands=[];names=[]
with (root/'experiment/gnina_screen/all_verified_states.sdf').open('rb') as f:
 for m in Chem.ForwardSDMolSupplier(f,removeHs=False):
  if m is None or m.GetProp('_Name') not in ids: continue
  sid=m.GetProp('_Name'); ids.remove(sid); ligands.append(plf.Molecule.from_rdkit(m));names.append(sid)
  if not ids: break
with (root/'experiment/expanded_screen/inputs/receptor/reference_B5O.sdf').open('rb') as f:
 reference=next(iter(Chem.ForwardSDMolSupplier(f,removeHs=False)),None)
if reference is None: raise RuntimeError('B5O reference cannot be read')
ligands.append(plf.Molecule.from_rdkit(Chem.AddHs(reference,addCoords=True)));names.append('B5O_crystal')
fp=plf.Fingerprint(count=True).run_from_iterable(ligands,protein,n_jobs=1,progress=False)
df=fp.to_dataframe();df.index=names;df.to_csv(p/'prolif_top5_fingerprint.csv')
details=[]
for i, interactions in fp.ifp.items():
 for (ligres,protres),types in interactions.items():
  for typ,events in types.items():
   for event in events:
    details.append({'state_id':names[i],'ligand_residue':str(ligres),'protein_residue':str(protres),'interaction':typ,'distance_A':event.get('distance'), 'metadata':str(event)})
pd.DataFrame(details).to_csv(p/'prolif_top5_interactions.csv',index=False)
(p/'prolif_top5_metadata.json').write_text(json.dumps({'tool':'ProLIF','version':plf.__version__,'state_ids':names,'missing_state_ids':list(ids),'protein':'complex_H_review.pdb ATOM records only','limitations':'Exploratory: protein parsing, protonation, cofactor and residue typing require independent verification; no binding affinity claim.'},indent=2),encoding='utf-8')
print(df.to_string())
