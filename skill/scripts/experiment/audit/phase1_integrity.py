import csv, json, hashlib, collections, time
from pathlib import Path
import argparse
from rdkit import Chem, RDLogger
RDLogger.DisableLog('rdApp.*')
b=Path(__file__).resolve().parents[4]; e=b/'experiment'; start=time.time()
parser=argparse.ArgumentParser(description='Historical phase-1 audit; archived predock input is optional and explicit.')
parser.add_argument('--predock-verified',type=Path,help='Historical verified.sdf to include in the provenance hashes')
predock=parser.parse_args().predock_verified
splits=list(csv.DictReader((e/'training/DHODH_split.csv').open(encoding='utf-8-sig',newline='')))
by_scaf=collections.defaultdict(set); by_smiles=collections.defaultdict(set); by_id=collections.defaultdict(set)
for r in splits:
 for m,k in [(by_scaf,'scaffold'),(by_smiles,'canonical_smiles'),(by_id,'chembl_id')]: m[r[k]].add(r['split'])
leaks={name:{k:sorted(v) for k,v in m.items() if len(v)>1} for name,m in [('scaffold',by_scaf),('smiles',by_smiles),('chembl_id',by_id)]}
sdf=e/'gnina_screen/all_verified_states.sdf'; counts=collections.Counter(); invalid=collections.Counter(); missing_props=collections.Counter(); records=0; bad_parse=0
with sdf.open('rb') as f:
 for m in Chem.ForwardSDMolSupplier(f,removeHs=False,sanitize=False):
  records+=1
  if m is None: bad_parse+=1; continue
  name=m.GetProp('_Name'); counts[name]+=1
  for p in ['CNNscore','CNNaffinity','minimizedAffinity']:
   if not m.HasProp(p): missing_props[p]+=1
  try: Chem.SanitizeMol(Chem.Mol(m))
  except Exception: invalid[name]+=1
files=[e/'training/metrics.json',e/'training/DHODH_split.csv',e/'gnina_screen/all_verified_states.sdf']+list((e/'models').glob('*'))
if predock:
 predock=predock.expanduser().resolve()
 if not predock.is_file(): raise FileNotFoundError(predock)
 files.append(predock)
hashes={str(p.relative_to(b)):hashlib.file_digest(p.open('rb'),'sha256').hexdigest() for p in files if p.is_file()}
out={'split_rows':len(splits),'split_counts':dict(collections.Counter(r['split'] for r in splits)),'overlap_counts':{k:len(v) for k,v in leaks.items()},'overlap_examples':{k:dict(list(v.items())[:10]) for k,v in leaks.items()},'output_pose_records':records,'parse_failures':bad_parse,'unique_state_ids':len(counts),'pose_count_distribution':dict(collections.Counter(counts.values())),'missing_properties':dict(missing_props),'sanitize_failure_pose_count':sum(invalid.values()),'sanitize_failure_state_count':len(invalid),'sanitize_failure_states':dict(invalid),'sha256':hashes,'elapsed_seconds':time.time()-start}
(e/'audit/phase1_integrity.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in out.items() if k not in ('sanitize_failure_states','sha256','overlap_examples')},ensure_ascii=False))
