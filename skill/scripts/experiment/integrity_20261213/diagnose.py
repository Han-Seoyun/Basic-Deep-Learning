import csv,json,collections
from pathlib import Path
from rdkit import Chem,RDLogger
RDLogger.DisableLog('rdApp.*')
b=Path(__file__).resolve().parents[4]; p=b/'experiment/expanded_screen/inputs'; e=b/'experiment'; ids=set(json.loads((e/'audit/phase1_integrity.json').read_text(encoding='utf-8'))['sanitize_failure_states']); parents={r['id']:r for r in csv.DictReader((p/'verified_parents.csv').open(encoding='utf-8-sig'))}; states={r['state_id']:r for r in csv.DictReader((p/'verified_states.csv').open(encoding='utf-8-sig'))}
def get(path):
 d={}
 with path.open('rb') as f:
  for m in Chem.ForwardSDMolSupplier(f,sanitize=False,removeHs=False):
   if m is not None and m.GetProp('_Name') in ids and m.GetProp('_Name') not in d: d[m.GetProp('_Name')]=m
 return d
ins=get(p/'verified.sdf'); outs=get(e/'gnina_screen/all_verified_states.sdf'); rows=[]
for sid in sorted(ids):
 s=states[sid]; inp=ins[sid]; out=outs[sid]
 def issues(m):
  try: Chem.SanitizeMol(Chem.Mol(m)); return ''
  except Exception as ex: return str(ex)
 rows.append({'state_id':sid,'parent_id':s['id'],'parent_smiles':parents[s['id']]['canonical_smiles'],'state_smiles':s['state_smiles'],'input_sanitize_error':issues(inp),'output_sanitize_error':issues(out),'input_atoms':inp.GetNumAtoms(),'output_atoms':out.GetNumAtoms(),'input_formal_charge':Chem.GetFormalCharge(inp),'output_formal_charge':Chem.GetFormalCharge(out)})
with ((Path(__file__).resolve().parents[4] / "experiment" / "integrity_20261213")/'invalid_state_diagnosis.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0]); w.writeheader(); w.writerows(rows)
print(json.dumps(rows,ensure_ascii=False,indent=2))
