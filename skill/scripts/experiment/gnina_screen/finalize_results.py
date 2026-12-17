import argparse
from rdkit import Chem, RDLogger
from pathlib import Path
import csv,json,collections
RDLogger.DisableLog('rdApp.warning'); RDLogger.DisableLog('rdApp.error')
base=Path(__file__).resolve().parents[4]; d=base/'experiment'/'gnina_screen'
parser=argparse.ArgumentParser(description='Historical GNINA finalizer; requires archived predock tables explicitly.')
parser.add_argument('--predock-dir',type=Path,required=True,help='Directory containing verified.sdf and verified_*.csv')
predock=parser.parse_args().predock_dir.expanduser().resolve()
for required in ('verified.sdf','verified_states.csv','verified_parents.csv'):
 if not (predock/required).is_file(): raise FileNotFoundError(predock/required)
def read_sdf(p):
 with p.open('rb') as f: return [m for m in Chem.ForwardSDMolSupplier(f,removeHs=False,sanitize=False) if m is not None]
inputs=read_sdf(predock/'verified.sdf'); outputs=read_sdf(d/'all_verified_states.sdf')
expected=collections.Counter(m.GetProp('_Name') for m in inputs)
actual=collections.Counter(m.GetProp('_Name') for m in outputs)
posegroups=collections.defaultdict(list)
for m in outputs: posegroups[m.GetProp('_Name')].append(m)
# input metadata maps
with (predock/'verified_states.csv').open(encoding='utf-8-sig',newline='') as f: states=list(csv.DictReader(f))
with (predock/'verified_parents.csv').open(encoding='utf-8-sig',newline='') as f: parents=list(csv.DictReader(f))
state_meta={r['state_id']:r for r in states}; parent_meta={r['id']:r for r in parents}
state_rows=[]
for sid, ps in posegroups.items():
 m=ps[0]; sm=state_meta.get(sid,{}); pid=sm.get('id',m.GetProp('parent_id') if m.HasProp('parent_id') else '')
 row={'state_id':sid,'parent_id':pid,'state_smiles':sm.get('state_smiles',''),'charge':sm.get('charge',''),'pose_count':len(ps)}
 for prop in ('CNNscore','CNNaffinity','minimizedAffinity','CNN_VS','CNNaffinity_variance'):
  row[prop]=m.GetProp(prop) if m.HasProp(prop) else ''
 state_rows.append(row)
fields=list(state_rows[0]) if state_rows else []
with (d/'state_scores.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(sorted(state_rows,key=lambda r:r['state_id']))
# per parent: best pose across all enumerated states by CNNscore, while keeping scores and state counts
byparent=collections.defaultdict(list)
for r in state_rows: byparent[r['parent_id']].append(r)
parent_rows=[]
for pid,rs in byparent.items():
 best=max(rs,key=lambda r:float(r['CNNscore'] or '-inf'))
 meta=parent_meta.get(pid,{})
 parent_rows.append({'id':pid,'source':meta.get('source',''),'canonical_smiles':meta.get('canonical_smiles',''),'verified_states_expected':sum(1 for x in states if x['id']==pid),'states_docked':len(rs),'best_state_id':best['state_id'],'best_formal_charge':best['charge'],'best_CNNscore':best['CNNscore'],'best_CNNaffinity':best['CNNaffinity'],'best_minimizedAffinity':best['minimizedAffinity'],'best_CNN_VS':best['CNN_VS'],'best_state_smiles':best['state_smiles'],'gnn_pIC50_mean':meta.get('gnn_pIC50_mean',''),'ecfp_extratrees_pIC50':meta.get('ecfp_extratrees_pIC50',''),'Solubility_AqSolDB':meta.get('Solubility_AqSolDB',''),'AMES':meta.get('AMES',''),'hERG':meta.get('hERG',''),'DILI':meta.get('DILI','')})
parent_rows.sort(key=lambda r:float(r['best_CNNscore'] or '-inf'),reverse=True)
pfields=list(parent_rows[0])
with (d/'parent_scores.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=pfields); w.writeheader(); w.writerows(parent_rows)
missing=sorted(set(expected)-set(actual)); extra=sorted(set(actual)-set(expected)); wrong={sid:n for sid,n in actual.items() if n!=9}
summary={'input_state_records':len(inputs),'output_pose_records':len(outputs),'unique_input_state_ids':len(expected),'unique_output_state_ids':len(actual),'parents_expected':len({x['id'] for x in states}),'parents_with_output':len(byparent),'missing_state_ids':missing,'extra_state_ids':extra,'pose_count_mismatches':wrong,'all_states_present':not missing and not extra and not wrong,'states_with_9_poses':sum(actual[sid]==9 for sid in actual),'states_with_other_pose_count':{sid:n for sid,n in actual.items() if n!=9},'parents_ranked':len(parent_rows),'top10':[{k:r[k] for k in ('id','source','best_state_id','best_CNNscore','best_CNNaffinity','best_minimizedAffinity','best_CNN_VS','gnn_pIC50_mean','ecfp_extratrees_pIC50')} for r in parent_rows[:10]]}
(d/'final_validation.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False,indent=2))

