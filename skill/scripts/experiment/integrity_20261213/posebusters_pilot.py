from pathlib import Path
import csv,sys,time,json,os
from rdkit import Chem,RDConfig,RDLogger
RDLogger.DisableLog('rdApp.*')
configured=os.environ.get('DHODH_LOCAL_RUNTIME','').strip()
vendor=(Path(configured).expanduser()/'posebusters_deps').resolve() if configured else None
if vendor and vendor.is_dir(): sys.path.insert(0,str(vendor))
rdkit_data=os.environ.get('RDKIT_DATA_DIR','').strip()
if rdkit_data: RDConfig.RDDataDir=rdkit_data
from posebusters import PoseBusters
b=Path(__file__).resolve().parents[4]; d=(Path(__file__).resolve().parents[4] / "experiment" / "integrity_20261213")
with (d/'parent_scores_valid.csv').open(encoding='utf-8-sig',newline='') as f: rows=list(csv.DictReader(f))[:5]
ids={r['best_state_id'] for r in rows}; mols={}
with (b/'experiment/gnina_screen/all_verified_states.sdf').open('rb') as f:
 for m in Chem.ForwardSDMolSupplier(f,sanitize=False,removeHs=False):
  if m and m.GetProp('_Name') in ids and m.GetProp('_Name') not in mols: mols[m.GetProp('_Name')]=m
rec=Chem.MolFromPDBBlock((b/'experiment/expanded_screen/inputs/receptor/complex_H_review.pdb').read_text(),sanitize=False,removeHs=False)
t=time.time(); pb=PoseBusters(config='dock',max_workers=0); frames=[]
for sid,m in mols.items():
 try:
  x=pb.bust(mol_pred=m,mol_cond=rec,full_report=True); x.insert(0,'state_id',sid);frames.append(x)
 except Exception as ex: print(sid,repr(ex))
import pandas as pd
if frames: pd.concat(frames).to_csv(d/'posebusters_top5_pilot.csv',index=False,encoding='utf-8-sig')
print(json.dumps({'requested':len(ids),'evaluated':len(frames),'seconds':time.time()-t}))
