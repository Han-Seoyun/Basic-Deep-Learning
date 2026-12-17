from pathlib import Path
import json
from collections import defaultdict
import pandas as pd
from rdkit import Chem, rdBase
from rdkit.Chem.Scaffolds import MurckoScaffold
p=(Path(__file__).resolve().parents[4] / "experiment" / "research_analysis")
d=pd.read_csv(p.parent/'training/DHODH_split.csv')
groups=defaultdict(set); scaffolds=defaultdict(set);invalid=[]
for i,r in d.iterrows():
 m=Chem.MolFromSmiles(r.canonical_smiles)
 if m is None: invalid.append(int(i));continue
 groups[Chem.MolToSmiles(m,isomericSmiles=True)].add(r.split)
 scaffolds[MurckoScaffold.MurckoScaffoldSmiles(mol=m,includeChirality=False)].add(r.split)
cross_mol={k:sorted(v) for k,v in groups.items() if len(v)>1};cross_scaffold={k:sorted(v) for k,v in scaffolds.items() if len(v)>1}
result={'rdkit_version':rdBase.rdkitVersion,'rows':len(d),'invalid_rows':invalid,'unique_canonical_isomeric_smiles':len(groups),'cross_split_exact_smiles_count':len(cross_mol),'cross_split_murcko_scaffold_count':len(cross_scaffold),'cross_split_scaffolds':cross_scaffold,'caution':'Does not establish absence of assay, analog, stereoisomer or pretraining leakage.'}
(p/'split_integrity.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in result.items() if k!='cross_split_scaffolds'},indent=2))
