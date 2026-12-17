from pathlib import Path
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from rdkit import Chem, DataStructs, rdBase
from rdkit.Chem import Descriptors, rdFingerprintGenerator
from rdkit.Chem.Scaffolds import MurckoScaffold
from sklearn.decomposition import PCA

root=(Path(__file__).resolve().parents[4] / "experiment")
out=(Path(__file__).resolve().parents[4] / "experiment" / "research_analysis")
rng=np.random.default_rng(42)
datasets={
 'ChEMBL_docked':pd.read_csv(root/'integrity_20261213/parent_scores_valid.csv').query("source == 'ChEMBL'").canonical_smiles.tolist(),
 'REINVENT_prior':pd.read_csv(root/'generated/reinvent_raw.csv').SMILES.tolist(),
 'DHODH_train':pd.read_csv(root/'training/DHODH_split.csv').query("split == 'train'").canonical_smiles.tolist(),
}
gen=rdFingerprintGenerator.GetMorganGenerator(radius=2,fpSize=2048)
data={}; summary={}
for name,smiles in datasets.items():
 mols=[Chem.MolFromSmiles(str(s)) for s in smiles]
 mols=[m for m in mols if m is not None]
 unique={Chem.MolToSmiles(m,isomericSmiles=True):m for m in mols}
 rows=[]
 for sm,m in unique.items():
  scaffold=MurckoScaffold.MurckoScaffoldSmiles(mol=m,includeChirality=False)
  rows.append({'group':name,'smiles':sm,'scaffold':scaffold,'mw':Descriptors.MolWt(m),'logp':Descriptors.MolLogP(m),'tpsa':Descriptors.TPSA(m)})
 data[name]=rows
 summary[name]={'input_count':len(smiles),'valid_count':len(mols),'validity':len(mols)/len(smiles),'unique_count':len(unique),'uniqueness_of_valid':len(unique)/len(mols),'unique_scaffolds_including_acyclic':len({r['scaffold'] for r in rows})}
train=set(r['smiles'] for r in data['DHODH_train'])
frames=[]
for name,rows in data.items():
 mols=[Chem.MolFromSmiles(r['smiles']) for r in rows]; fps=[gen.GetFingerprint(m) for m in mols]
 indices=rng.choice(len(rows),size=min(500,len(rows)),replace=False)
 sampled=[fps[i] for i in indices]
 sums=[]
 for i,fp in enumerate(sampled[:-1]): sums.extend(DataStructs.BulkTanimotoSimilarity(fp,sampled[i+1:]))
 summary[name]['internal_diversity_500_sample']=float(1-np.mean(sums))
 summary[name]['sample_size']=len(indices)
 summary[name]['not_exact_train_fraction']=sum(r['smiles'] not in train for r in rows)/len(rows)
 for i in indices:
  arr=np.zeros((2048,),dtype=np.uint8); DataStructs.ConvertToNumpyArray(fps[i],arr); frames.append((rows[i],arr))
df=pd.DataFrame([r for r,_ in frames]); x=np.array([a for _,a in frames]); xy=PCA(n_components=2,random_state=42).fit_transform(x);df['PCA1']=xy[:,0];df['PCA2']=xy[:,1];df.to_csv(out/'chemical_space_sample.csv',index=False)
fig,ax=plt.subplots(figsize=(7,5))
for name,g in df.groupby('group'): ax.scatter(g.PCA1,g.PCA2,s=9,alpha=.35,label=name)
ax.set(xlabel='Morgan fingerprint PCA 1',ylabel='Morgan fingerprint PCA 2');ax.legend();fig.tight_layout();fig.savefig(out/'chemical_space_pca.png',dpi=180);plt.close(fig)
(out/'chemical_space_metrics.json').write_text(json.dumps({'rdkit_version':rdBase.rdkitVersion,'seed':42,'fingerprint':'Morgan radius 2, 2048 bits','novelty_reference':'exact canonical isomeric SMILES in DHODH training split, not all ChEMBL or patents','groups':summary},indent=2),encoding='utf-8')
print(json.dumps(summary,indent=2))
