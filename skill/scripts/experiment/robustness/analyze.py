"""Recompute selection, ablation, paired uncertainty and matched sampling metrics offline."""
from pathlib import Path
import argparse, hashlib, json, tempfile
import numpy as np
import pandas as pd
from rdkit import Chem, DataStructs, rdBase
from rdkit.Chem import rdFingerprintGenerator
from rdkit.Chem.Scaffolds import MurckoScaffold

HERE = (Path(__file__).resolve().parents[4] / "experiment" / "robustness")
E = HERE.parent
G, T, S = "gnn_pIC50_mean", "ecfp_extratrees_pIC50", "nearest_train_tanimoto"
PRIMARY, ALT = "CHEMBL4931814", "CHEMBL5952135"
def frontier(df, activity):
    m = np.column_stack([activity, df.best_CNNaffinity, df.Solubility_AqSolDB, -df.AMES, -df.hERG, -df.DILI])
    assert np.isfinite(m).all()
    keep = np.ones(len(m),dtype=bool)
    for i in np.argsort(-m[:,0]):
        if keep[i]:
            keep &= ~(np.all(m[i]>=m,axis=1) & np.any(m[i]>m,axis=1))
    return df[keep]

def selection(out,p,a):
    scenarios, curves, members = [], [], []
    for scope,df,flag in [('initial',p,'front_activity_docking_admet'),('followup',a[a.standard_eligible],'pareto_6')]:
        baseline = set(df.loc[df[flag],'id'])
        for name,values in [('AttentiveFP',df[G]),('ExtraTrees',df[T]),('mean',(df[G]+df[T])/2),('minimum',df[[G,T]].min(axis=1))]:
            q = frontier(df, values)
            if name=='AttentiveFP' and set(q.id)!=baseline:
                raise ValueError('Original Pareto membership mismatch')
            hit = q[q[S]>=.40]
            inside = df[df[S]>=.40]
            rev = frontier(inside,values.loc[inside.index])
            scenarios.append(dict(scope=scope,activity=name,population=len(df),pareto=len(q),
                overlap=len(baseline & set(q.id)),after=len(hit),after_ids='|'.join(sorted(hit.id)),
                domain_first=len(inside),reverse=len(rev),reverse_ids='|'.join(sorted(rev.id))))
            members += [(scope,name,i) for i in q.id]
            for k in sorted(set(range(300,501,5)) | {399,401,406}):
                curves.append((scope,name,k/1000,int((q[S]>=k/1000).sum())))
    pd.DataFrame(scenarios).to_csv(out/'order.csv',index=False)
    pd.DataFrame(members,columns=['scope','activity','id']).to_csv(out/'members.csv',index=False)
    pd.DataFrame(curves,columns=['scope','activity','threshold','retained']).to_csv(out/'threshold.csv',index=False)
    comp=p[p.id.isin([PRIMARY,ALT])][['id','canonical_smiles',G,T,'model_gap',S,'best_CNNscore','best_CNNaffinity','Solubility_AqSolDB','AMES','hERG','DILI']]
    comp.to_csv(out/'candidates.csv',index=False)
    return dict(scenarios=[{k:v for k,v in r.items() if k!='reverse_ids'} for r in scenarios],candidates=comp.to_dict('records'))

def gates(g,t):
    both=(g>=6)&(t>=6)
    return [g>=6,t>=6,both,both&((g-t).abs()<=1.5)]

def ablation(out,p):
    z=pd.read_csv(E/'expanded_screen/inputs/scored_predictions.csv.gz')
    x=pd.read_csv(E/'research_analysis/test_similarity_error_diagnostics.csv')
    y,g,t=x.pIC50,x.gnn_mean,x.ecfp_extratrees
    assert len(x)==253 and len(z)==158621 and x.chembl_id.is_unique
    rows=[]
    for name,obs,screen in zip(['AttentiveFP','ExtraTrees','both','both_gap'],gates(g,t),gates(z[G],z[T])):
        tp=int((obs & (y>=6)).sum())
        rows.append(dict(gate=name,selected=int(obs.sum()),TP=tp,precision=tp/int(obs.sum()),recall=tp/int((y>=6).sum()),screen=int(screen.sum())))
    pd.DataFrame(rows).to_csv(out/'ablation.csv',index=False)
    s=pd.DataFrame(dict(G=(g-y)**2,E=(t-y)**2,N=1)).groupby(x.scaffold,dropna=False).sum().to_numpy()
    rng=np.random.default_rng(42)
    b=s[rng.integers(0,len(s),size=(10000,len(s)))].sum(axis=1)
    delta=np.sqrt(b[:,1]/b[:,2])-np.sqrt(b[:,0]/b[:,2])
    return dict(gates=rows,positive=int((y>=6).sum()),test_n=len(y),groups=len(s),largest=int(s[:,2].max()),
        extra_minus_gnn=float(np.sqrt(((t-y)**2).mean())-np.sqrt(((g-y)**2).mean())),
        paired_scaffold_bootstrap_95=np.quantile(delta,[.025,.975]).tolist(),
        test_below_or_equal_candidate={cid:int((x.nearest_train<=p.loc[p.id==cid,S].item()).sum()) for cid in (PRIMARY,ALT)})

def diversity(out):
    # IntDiv uses all valid samples INCLUDING duplicates and self pairs, radius 2 and 1024 bits.
    gen=rdFingerprintGenerator.GetMorganGenerator(radius=2,fpSize=1024)
    parent=Chem.MolFromSmiles((E/'generated/seeded/parent.smi').read_text().strip())
    records=[]
    for folder in sorted((HERE/'samples').iterdir()):
        tag,seed=folder.name.split('_')
        src=folder/'raw.csv'
        meta=json.loads((folder/'provenance.json').read_bytes())
        assert hashlib.sha256(src.read_bytes()).hexdigest()==meta['raw_sha256'] and meta['seed']==int(seed)
        raw=pd.read_csv(src,keep_default_na=False)
        assert len(raw)==512
        with rdBase.BlockLogs():
            mols=[m for sm in raw.SMILES if sm and (m:=Chem.MolFromSmiles(sm)) and m.GetNumAtoms()]
        keys=[Chem.MolToSmiles(m) for m in mols]
        conn={Chem.MolToSmiles(m,isomericSmiles=False) for m in mols}
        cores=[MurckoScaffold.MurckoScaffoldSmiles(mol=m,includeChirality=False) for m in mols]
        fps=[gen.GetFingerprint(m) for m in mols]
        n=len(fps)
        similarity=sum(sum(DataStructs.BulkTanimotoSimilarity(fp,fps)) for fp in fps)/n**2
        records.append(dict(method=tag,seed=int(seed),requested=len(raw),valid=n,valid_rate=n/len(raw),
            unique=len(set(keys)),unique_rate=len(set(keys))/n,parent_copies=keys.count(Chem.MolToSmiles(parent)),
            unique_nonparent=len(set(keys)-{Chem.MolToSmiles(parent)}),connectivity=len(conn),
            ring_scaffolds=len(set(cores)-{''}),acyclic=cores.count(''),IntDiv=1-similarity,
            parent_similarity=np.mean(DataStructs.BulkTanimotoSimilarity(gen.GetFingerprint(parent),fps))))
    d=pd.DataFrame(records)
    assert len(d)==6 and all(set(f.seed)=={41,73,103} for _,f in d.groupby('method'))
    d.to_csv(out/'diversity.csv',index=False)
    return d.groupby('method').mean(numeric_only=True).drop(columns='seed').round(6).to_dict('index')

def run(out):
    p=pd.read_csv(E/'research_analysis/pareto_scenarios.csv')
    a=pd.read_csv(E/'analogue_evaluation/analogue_results.csv')
    assert len(p)==2507 and len(a)==262 and a.id.is_unique and p.id.is_unique
    hits=a[a.exploratory_hit]
    counts=a.scaffold_id.value_counts()
    fail=a.admet_failed.dropna().str.split('|',regex=False).explode().value_counts()
    summary=dict(selection(out,p,a),ablation=ablation(out,p),samplings_mean_3_seeds=diversity(out),
        standardization=json.loads((HERE/'quality.json').read_bytes()),
        analogue=dict(singleton_scaffolds=int(counts.eq(1).sum()),largest=int(counts.max()),unspecified=int(a.unspecified_stereo.sum()),
            hits_distinct_connectivities=hits.connectivity.nunique(),hits_other_connectivities=hits.loc[~hits.same_connectivity_as_parent,'connectivity'].nunique(),
            hits_missing_stereo=hits.loc[hits.unspecified_stereo,'id'].tolist(),hits_parent_connectivity=hits.loc[hits.same_connectivity_as_parent,'id'].tolist(),
            failure_counts_nonexclusive=fail.to_dict()))
    (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--check',action='store_true')
    if cli.parse_args().check:
        with tempfile.TemporaryDirectory() as tmp:
            run(Path(tmp))
            for f in Path(tmp).iterdir():
                if f.read_text(encoding='utf8')!=(HERE/f.name).read_text(encoding='utf8'):
                    raise ValueError(f'Replay mismatch {f.name}')
        print('Robustness, ablation and six REINVENT samples verified')
    else:
        run(HERE)