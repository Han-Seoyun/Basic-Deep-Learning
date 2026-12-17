import requests,json,time,re
import numpy as np,pandas as pd
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from rdkit import Chem,RDLogger
from rdkit.Chem.Scaffolds import MurckoScaffold
RDLogger.DisableLog('rdApp.*')
ROOT=Path.cwd().resolve()/'experiment';BASE='https://www.ebi.ac.uk/chembl/api/data/'
TARGETS=[('DHODH','CHEMBL1966','6J3B'),('MEN1','CHEMBL1615381','8E90'),('KDM1A','CHEMBL6136','6TUY'),('ENPP1','CHEMBL5925','6WEW'),('WEE1','CHEMBL5491','5V5Y')]
def fetch(url,params=None):
 for i in range(4):
  try:
   r=requests.get(url,params=params,timeout=90);r.raise_for_status();return r.json()
  except Exception:
   if i==3:raise
   time.sleep(2)
def work(t):
 name,tid,pdb=t
 records={}
 for endpoint,key in [('activity','activities'),('assay','assays')]:
  old=ROOT/f'raw/dhodh_{endpoint}.json'
  if name=='DHODH' and old.exists():records[key]=json.loads(old.read_text());continue
  rows=[];offset=0
  while True:
   params={'target_chembl_id':tid,'limit':1000,'offset':offset}
   if endpoint=='activity':params.update(standard_type='IC50',standard_relation='=',standard_units='nM',assay_type='B')
   d=fetch(BASE+endpoint+'.json',params);rows+=d[key]
   if not d['page_meta']['next']:break
   offset+=1000
  records[key]=rows;(ROOT/f'raw/{name}_{endpoint}.json').write_text(json.dumps(rows))
 pdbmeta=fetch(f'https://data.rcsb.org/rest/v1/core/entry/{pdb}')
 (ROOT/f'raw/pdb_{pdb}.json').write_text(json.dumps(pdbmeta))
 assays={x['assay_chembl_id']:x for x in records['assays']};valid=[];reject={}
 for a in records['activities']:
  assay=assays.get(a['assay_chembl_id'],{})
  reason=None
  if a['standard_type']!='IC50' or a['standard_relation']!='=' or a['standard_units']!='nM' or a['assay_type']!='B':reason='endpoint'
  elif assay.get('confidence_score')!=9 or assay.get('variant_sequence') or re.search(r'\bmutant\b|\bmutated\b',assay.get('description',''),re.I):reason='target_confidence_or_variant'
  elif a.get('data_validity_comment') or a.get('potential_duplicate'):reason='validity_or_duplicate_flag'
  elif not a.get('canonical_smiles') or '.' in a['canonical_smiles']:reason='missing_or_multifragment'
  try:value=float(a['standard_value'])
  except (TypeError,ValueError):value=0
  if not reason and value<=0:reason='invalid_value'
  mol=Chem.MolFromSmiles(a['canonical_smiles']) if not reason else None
  if not reason and mol is None:reason='invalid_smiles'
  if reason:reject[reason]=reject.get(reason,0)+1;continue
  smi=Chem.MolToSmiles(mol,isomericSmiles=True);sc=MurckoScaffold.MurckoScaffoldSmiles(mol=mol,includeChirality=False)
  valid.append({'chembl_id':a['molecule_chembl_id'],'canonical_smiles':smi,'scaffold':sc or '__acyclic__','pIC50':9-np.log10(value),'assay_id':a['assay_chembl_id'],'activity_id':a['activity_id'],'document_id':a['document_chembl_id']})
 df=pd.DataFrame(valid);df.to_csv(ROOT/f'training/{name}_accepted_measurements.csv',index=False)
 rows=[];conflicts=0
 for smi,g in df.groupby('canonical_smiles',sort=True):
  if g.pIC50.max()-g.pIC50.min()>1:conflicts+=1;continue
  rows.append({'chembl_id':g.chembl_id.iloc[0],'canonical_smiles':smi,'scaffold':g.scaffold.iloc[0],'pIC50':g.pIC50.median(),'n_measurements':len(g),'pIC50_range':g.pIC50.max()-g.pIC50.min(),'assay_ids':';'.join(sorted(set(g.assay_id)))})
 clean=pd.DataFrame(rows);clean.to_csv(ROOT/f'training/{name}_curated.csv',index=False)
 out={'target':name,'chembl_id':tid,'retrieved_activity_rows':len(records['activities']),'exact_binding_ic50_nm_rows':sum(a['standard_type']=='IC50' and a['standard_relation']=='=' and a['standard_units']=='nM' and a['assay_type']=='B' for a in records['activities']),'accepted_measurements':len(df),'conflicting_structures_removed':conflicts,'curated_unique_structures':len(clean),'murcko_scaffolds':clean.scaffold.nunique(),'pIC50_min':clean.pIC50.min(),'pIC50_max':clean.pIC50.max(),'pIC50_ge6':int((clean.pIC50>=6).sum()),'rejections':reject,'pdb':pdb,'resolution':pdbmeta['rcsb_entry_info']['resolution_combined'][0]}
 print(out,flush=True);return out
with ThreadPoolExecutor(max_workers=3) as ex: results=list(ex.map(work,TARGETS))
(ROOT/'target_comparison.json').write_text(json.dumps(results,indent=2));pd.DataFrame(results).drop(columns='rejections').to_csv(ROOT/'target_comparison.csv',index=False)
