"""Optional source rebuild. Never changes the original molecular split."""
from pathlib import Path
from importlib.metadata import version
import json
import pandas as pd
import numpy as np
from rdkit import Chem
from chembl_structure_pipeline import standardizer
from datasail.cluster.ecfp import run_ecfp
from datasail.reader.utils import DataSet
H=(Path(__file__).resolve().parents[4] / "experiment" / "robustness")
d=pd.read_csv(H.parent/'training/DHODH_split.csv')
records=[]
for r in d.itertuples():
    m=Chem.MolFromSmiles(r.canonical_smiles)
    std=standardizer.standardize_mol(m)
    parent,excluded=standardizer.get_parent_mol(std)
    records.append(dict(chembl_id=r.chembl_id,split=r.split,canonical=Chem.MolToSmiles(m),standardized=Chem.MolToSmiles(std),parent=Chem.MolToSmiles(parent),flag_excluded=excluded))
u=pd.DataFrame(records)
u.to_csv(H/'standardized.csv',index=False)
print('standardized',len(u),flush=True)
ids=d.chembl_id.tolist()
ds=DataSet(type='M',names=ids.copy(),data=dict(zip(ids,u.parent)),id_map={i:i for i in ids})
run_ecfp(ds)
assert ds.cluster_names==ids
matrix=ds.cluster_similarity
assert matrix.shape==(len(ids),len(ids)) and np.allclose(matrix,matrix.T)
train=np.where(d.split=='train')[0]
test=np.where(d.split=='test')[0]
def stats(tr,te):
    sim=matrix[np.ix_(te,tr)]
    return sim.max(axis=1),np.array(ids)[tr[sim.argmax(axis=1)]]
v,nearest=stats(train,test)
pd.DataFrame(dict(id=d.chembl_id.iloc[test],nearest_id=nearest,max_similarity=v)).to_csv(H/'datasail_neighbors.csv',index=False)
rng=np.random.default_rng(42)
random=[]
for _ in range(100):
    order=rng.permutation(len(d))
    random.append(stats(order[:len(train)],order[-len(test):])[0].mean())
cross=u.groupby('parent').split.nunique()
out=dict(versions={k:version(k) for k in ('chembl_structure_pipeline','datasail','rdkit','cvxpy','numpy','pandas')},
         records=len(u),standardized_changed=int((u.standardized!=u.canonical).sum()),parent_changed=int((u.parent!=u.canonical).sum()),
         parent_overlap=int((cross>1).sum()),exclusion_flags=int(u.flag_excluded.sum()),
         method='DataSAIL run_ecfp, 1024-bit radius 2 Tanimoto, standardized parent. Different from original 2048-bit domain check. No resplitting of models.',
         test_mean_max=float(v.mean()),test_count_ge_080=int((v>=.8).sum()),mean_random_100=float(np.mean(random)),random_p025_p975=np.quantile(random,[.025,.975]).tolist())
(H/'quality.json').write_text(json.dumps(out,indent=2))
print(out)