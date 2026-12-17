import os,sys,csv,time,json,traceback
from pathlib import Path
from rdkit import Chem,RDConfig,RDLogger
RDLogger.DisableLog('rdApp.*');b=Path(__file__).resolve().parents[4];d=(Path(__file__).resolve().parents[4] / "experiment" / "research_analysis")
from local_runtime import prepend_vendor
prepend_vendor('posebusters_deps')
rdkit_data=os.environ.get('RDKIT_DATA_DIR','').strip()
if rdkit_data: RDConfig.RDDataDir=rdkit_data
from posebusters import PoseBusters
import pandas as pd
rows=list(csv.DictReader((b/'experiment/integrity_20261213/parent_scores_valid.csv').open(encoding='utf-8-sig',newline=''))); ids={r['best_state_id'] for r in rows}; output=d/'posebusters_representatives.csv'; errors=d/'posebusters_failures.jsonl';done=set()
if output.exists(): done=set(pd.read_csv(output).state_id)
ids-=done; rec=Chem.MolFromPDBBlock((b/'experiment/expanded_screen/inputs/receptor/complex_H_review.pdb').read_text(),sanitize=False,removeHs=False); pb=PoseBusters(config='dock',max_workers=0); start=time.time(); count=0
with (b/'experiment/gnina_screen/all_verified_states.sdf').open('rb') as f:
 for m in Chem.ForwardSDMolSupplier(f,sanitize=False,removeHs=False):
  if m is None: continue
  sid=m.GetProp('_Name')
  if sid not in ids: continue
  ids.remove(sid)
  try:
   frame=pb.bust(mol_pred=m,mol_cond=rec,full_report=True);frame.insert(0,'state_id',sid);frame.to_csv(output,mode='a',index=False,header=not output.exists(),encoding='utf-8')
  except Exception as ex:
   with errors.open('a',encoding='utf-8') as ef:ef.write(json.dumps({'state_id':sid,'error':repr(ex)})+'\n')
  count+=1
  if count%25==0: print(json.dumps({'processed_this_run':count,'remaining':len(ids),'seconds':time.time()-start}),flush=True)
print(json.dumps({'finished':True,'processed_this_run':count,'remaining':len(ids),'seconds':time.time()-start}),flush=True)
