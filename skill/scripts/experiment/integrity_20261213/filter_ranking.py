import csv,json,collections
from pathlib import Path
b=Path(__file__).resolve().parents[4]; e=b/'experiment'; d=(Path(__file__).resolve().parents[4] / "experiment" / "integrity_20261213")
bad=set(json.loads((e/'audit/phase1_integrity.json').read_text(encoding='utf-8'))['sanitize_failure_states'])
def rows(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
states=rows(e/'gnina_screen/state_scores.csv'); parents=rows(e/'gnina_screen/parent_scores.csv'); groups=collections.defaultdict(list)
for s in states:
 if s['state_id'] not in bad: groups[s['parent_id']].append(s)
result=[]
for p in parents:
 valid=groups[p['id']]
 if not valid: continue
 best=max(valid,key=lambda x:float(x['CNNscore']))
 q=dict(p); q.update(states_docked=len(valid),best_state_id=best['state_id'],best_formal_charge=best['charge'],best_CNNscore=best['CNNscore'],best_CNNaffinity=best['CNNaffinity'],best_minimizedAffinity=best['minimizedAffinity'],best_CNN_VS=best['CNN_VS'],best_state_smiles=best['state_smiles']); result.append(q)
result.sort(key=lambda r:float(r['best_CNNscore']),reverse=True)
with (d/'parent_scores_valid.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=result[0]);w.writeheader();w.writerows(result)
top=['CHEMBL2139606','CHEMBL1601878','CHEMBL5487054','CHEMBL1181519','CHEMBL5941781']; old={r['id']:r for r in parents}; new={r['id']:r for r in result}
impact={i:{'original_state':old[i]['best_state_id'],'new_state':new[i]['best_state_id'],'affected':old[i]['best_state_id'] in bad} for i in top}
info={'input_states':len(states),'invalid_states':len(bad),'valid_states':sum(len(v) for v in groups.values()),'input_parents':len(parents),'retained_parents':len(result),'excluded_parents':[p['id'] for p in parents if p['id'] not in new],'original_top5':impact,'caveat':'Filtering invalid poses is not PoseBusters validation; any remaining alternate states are not independently validated.'}
(d/'ranking_audit.json').write_text(json.dumps(info,indent=2),encoding='utf-8');print(json.dumps(info,indent=2))
