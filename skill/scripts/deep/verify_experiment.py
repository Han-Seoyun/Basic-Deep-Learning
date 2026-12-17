"""Read-only check of the historical priority-100 snapshot, not the expanded selection."""
import json,hashlib
from pathlib import Path
import pandas as pd,numpy as np
ROOT=Path(__file__).resolve().parents[3]/'experiment'
def load(path):return json.loads((ROOT/path).read_bytes())
def main():
 split=pd.read_csv(ROOT/'training/DHODH_split.csv');held=pd.read_csv(ROOT/'training/DHODH_predictions.csv');priority=pd.read_csv(ROOT/'screening/docking_priority_100.csv');checks={}
 checks['training_unique_structures']=split.canonical_smiles.is_unique
 checks['split_row_ids_match_predictions']=split.canonical_smiles.tolist()==held.canonical_smiles.tolist()
 checks['scaffolds_disjoint']=all(not set(split.loc[split.split==a,'scaffold'])&set(split.loc[split.split==b,'scaffold']) for a,b in [('train','validation'),('train','test'),('validation','test')])
 for name in ['chembl','generated']:
  df=pd.read_csv(ROOT/f'screening/{name}_gnn_predictions.csv');s=load(f'screening/{name}_prediction_summary.json')
  checks[name+'_counts_match']=len(df)==s['predicted_rows']
  checks[name+'_finite_predictions']=bool(np.isfinite(df[['gnn_pIC50_mean','gnn_seed_sd','ecfp_extratrees_pIC50']]).all().all())
 checks['priority_100_unique_structures_scaffolds']=len(priority)==priority.canonical_smiles.nunique()==priority.scaffold.nunique()==100
 checks['priority_excludes_all_known_dhodh']=not priority.known_dhodh_any_activity.any()
 checks['priority_sources']=priority.source.value_counts().to_dict()=={'ChEMBL37':80,'REINVENT':20}
 checks['priority_neighborhood_60']=int((priority.nearest_train_tanimoto>=.4).sum())==60
 checks['priority_generated_novel_to_input']=bool(priority.loc[priority.source=='REINVENT','absent_from_chembl37_valid_canonical'].all())
 a=load('admet/run_metadata.json');b=load('generated/admet/run_metadata.json');checks['same_admet_weight_hashes']=sorted(x['sha256'] for x in a['weights'])==sorted(x['sha256'] for x in b['weights'])
 gen=load('generated/diversity_summary.json');checks['generated_prediction_counts']=b['ok']==gen['unique_valid_structures']==1947 and b['failed']==0
 counts=load('screening/admet_funnel.json')['counts'];checks['funnel_nonincreasing']=all(x>=y for x,y in zip(list(counts.values()),list(counts.values())[1:]));checks['population_count_matches_saved_metadata']=counts['input']==a['rows_done']
 from rdkit import Chem
 with (ROOT/'structures/docking_priority_100_input_states.sdf').open('rb') as stream:
  sdf=list(Chem.ForwardSDMolSupplier(stream,removeHs=False))
 prep=load('structures/ligand_preparation.json')
 checks['ligands_parse']=all(m is not None for m in sdf) and len(sdf)==prep['written']
 checks['six_figures_present']=len([p for p in (ROOT/'figures').glob('*.png') if not p.name.startswith('.')])==6
 checks={k:bool(v) for k,v in checks.items()}
 result={'checks':checks,'all_passed':all(checks.values()),'limits':['Does not validate clinical efficacy','GNINA docking and protonation checks not performed','No external prospective assay validation','ADMET percentile columns are not used as probabilities']}
 print(json.dumps(result,indent=2))
 if not result['all_passed']:
  raise SystemExit('Historical snapshot check failed')
if __name__=='__main__':main()
