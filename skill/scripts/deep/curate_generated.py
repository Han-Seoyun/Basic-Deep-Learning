import json,pandas as pd,numpy as np
from pathlib import Path
from rdkit import Chem,RDLogger
from rdkit.Chem import Descriptors,Crippen,QED,rdMolDescriptors,FilterCatalog
from rdkit.Chem.Scaffolds import MurckoScaffold
RDLogger.DisableLog('rdApp.*')
ROOT=Path.cwd().resolve();E=ROOT/'experiment';raw=pd.read_csv(E/'generated/reinvent_raw.csv');rows=[]
for i,r in raw.iterrows():
 m=Chem.MolFromSmiles(str(r.SMILES))
 if m is None or m.GetNumAtoms()==0:continue
 rows.append({'generated_id':f'REINVENT_{i+1:05d}','smiles':Chem.MolToSmiles(m,isomericSmiles=True),'scaffold':MurckoScaffold.MurckoScaffoldSmiles(mol=m,includeChirality=False) or '__acyclic__','NLL':r.NLL})
df=pd.DataFrame(rows);valid=len(df);df=df.drop_duplicates('smiles').copy();wanted=set(df.smiles);overlap=set()
for chunk in pd.read_csv(ROOT.parent/'admet_ai_inference/full_results/predictions.csv',usecols=['canonical_smiles','status'],chunksize=100000):overlap.update(wanted.intersection(chunk.loc[chunk.status=='ok','canonical_smiles']))
df['absent_from_chembl37_valid_canonical']=~df.smiles.isin(overlap);df.to_csv(E/'generated/generated_unique.csv',index=False)
df[['generated_id','smiles']].to_csv(E/'generated/admet_input.csv',index=False)
summary={'requested':2000,'returned_rows':len(raw),'rdkit_valid_rows':valid,'valid_fraction':valid/len(raw),'unique_valid_structures':len(df),'unique_fraction_of_valid':len(df)/valid,'absent_from_chembl37_valid_canonical':int(df.absent_from_chembl37_valid_canonical.sum()),'novel_fraction_of_unique':float(df.absent_from_chembl37_valid_canonical.mean()),'murcko_scaffolds':df.scaffold.nunique(),'novelty_scope':'Exact canonical isomeric SMILES against all 2,897,804 successful ChEMBL37 predictions; failed inputs excluded; no tautomer equivalence, no PubChem or patent novelty claim','target_conditioned':False}
(E/'generated/diversity_summary.json').write_text(json.dumps(summary,indent=2));print(summary)
