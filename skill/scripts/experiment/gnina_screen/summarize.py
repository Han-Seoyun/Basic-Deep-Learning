from rdkit import Chem, RDLogger
from pathlib import Path
import csv, json
RDLogger.DisableLog('rdApp.warning')
r=(Path(__file__).resolve().parents[4] / "experiment" / "gnina_screen")
base=r.parent

def mols(p):
 with p.open('rb') as f:
  return list(Chem.ForwardSDMolSupplier(f,removeHs=False,sanitize=False))
i=mols(base/'structures'/'docking_priority_100_input_states.sdf'); o=mols(r/'priority100.sdf')
inputs=[m.GetProp('_Name') for m in i if m]; groups={}
for m in o:
 if m: groups.setdefault(m.GetProp('_Name'),[]).append(m)
with (base/'screening'/'docking_priority_100.csv').open(encoding='utf-8-sig',newline='') as f: rows=list(csv.DictReader(f))
lookup={}
for row in rows:
 for k in ('chembl_id','generated_id'):
  if row.get(k): lookup[row[k]]=row
fields=['id','pose_count','CNNscore','CNNaffinity','minimizedAffinity','source','gnn_pIC50_mean','ecfp_extratrees_pIC50','Solubility_AqSolDB','AMES','hERG','DILI','canonical_smiles']
out=[]
for name, poses in groups.items():
 p=poses[0]; row=lookup.get(name,{})
 d={k:row.get(k,'') for k in fields}; d.update(id=name,pose_count=len(poses))
 for k in ('CNNscore','CNNaffinity','minimizedAffinity'): d[k]=p.GetProp(k) if p.HasProp(k) else ''
 out.append(d)
out.sort(key=lambda x:float(x['CNNscore']) if x['CNNscore'] else -1,reverse=True)
with (r/'priority100_summary.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(out)
summary={'input_records':len(i),'valid_input_records':len(inputs),'output_poses':len(o),'output_unique_ids':len(groups),'missing_ids':sorted(set(inputs)-set(groups)),'extra_ids':sorted(set(groups)-set(inputs)),'unmatched_metadata_ids':[x['id'] for x in out if x['id'] not in lookup], 'top10':out[:10]}
(r/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False,indent=2))

