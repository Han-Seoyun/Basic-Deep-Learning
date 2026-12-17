"""Additional sensitivity checks only, using exact submitted molecules without tautomer/stereo changes."""
from analogue_prepare import base, Chem, AllChem, pd, np, hashlib, cfg
import os
os.chdir(base)
src=pd.read_csv('selected.csv').set_index('id')
rows=[]
with Chem.SDWriter('input3.sdf') as writer:
    for pid in ['M2M_0172','M2M_0178']:
        s=src.at[pid,'canonical_smiles']
        m=Chem.MolFromSmiles(s)
        assert not any(a.GetNumRadicalElectrons() for a in m.GetAtoms())
        h=Chem.AddHs(m)
        opt=AllChem.ETKDGv3()
        opt.randomSeed=int(hashlib.sha256((pid+s+str(cfg['seed'])).encode()).hexdigest()[:7],16)
        assert AllChem.EmbedMolecule(h,opt)==0 and AllChem.MMFFHasAllMoleculeParams(h)
        assert AllChem.MMFFOptimizeMolecule(h,mmffVariant='MMFF94s',maxIters=1000)==0
        assert np.isfinite(h.GetConformer().GetPositions()).all()
        sid=pid+'_original'
        h.SetProp('_Name',sid)
        h.SetProp('state_smiles',s)
        h.SetProp('parent_id',pid)
        writer.write(h)
        rows.append(dict(id=pid,state_id=sid,state_smiles=s,charge=Chem.GetFormalCharge(h)))
mols=list(Chem.SDMolSupplier('input3.sdf'))
assert len(mols)==len(rows)
for r,m in zip(rows,mols):
    assert Chem.MolToSmiles(m)==r['state_smiles'] and m.GetProp('_Name')==r['state_id']
pd.DataFrame(rows).to_csv('supplementary_states.csv',index=False)

