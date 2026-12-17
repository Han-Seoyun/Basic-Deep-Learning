"""Validate GNINA output, select by CNNscore and run the same 22 pose checks as the original screen."""
import argparse, io, json
from pathlib import Path
import numpy as np
import pandas as pd
from rdkit import Chem, RDLogger
RDLogger.DisableLog('rdApp.warning')
from posebusters import PoseBusters

ROOT=Path(__file__).resolve().parents[2]/'experiment'
D=ROOT/'analogue_evaluation/docking'
def process(partial=False):
    states=pd.concat([pd.read_csv(D/n) for n in ['verified_states.csv','supplementary_states.csv']]).set_index('state_id')
    assert states.index.is_unique and len(states)==401 and states.id.nunique()==261
    rows=[]
    blocks={}
    for i in range(4):
        # Do not process a partial record while GNINA is writing a batch.
        data=(D/f'poses{i}.sdf').read_bytes().replace(b'\r\n',b'\n')
        raw=data.split(b'$$$$\n')
        if not partial: assert not raw[-1].strip()
        for record in raw[:-1]:
            m=next(Chem.ForwardSDMolSupplier(io.BytesIO(record+b'$$$$\n'),sanitize=False,removeHs=False))
            sid=m.GetProp('_Name')
            pid=m.GetProp('parent_id')
            assert states.loc[sid,'id']==pid
            assert states.loc[sid,'state_smiles']==m.GetProp('state_smiles')
            assert np.isfinite(m.GetConformer().GetPositions()).all()
            props={n:float(m.GetProp(n)) for n in ('CNNscore','CNNaffinity','minimizedAffinity','CNN_VS','CNNaffinity_variance')}
            assert np.isfinite(list(props.values())).all()
            error=Chem.SanitizeMol(Chem.Mol(m),catchErrors=True)
            rows.append(dict(id=pid,state_id=sid,batch=i,sanitize_ok=not bool(error),**props))
            blocks[len(rows)-1]=record+b'$$$$\n'
    scores=pd.DataFrame(rows)
    scores['pose']=scores.groupby('state_id').cumcount()+1
    counts=scores.state_id.value_counts()
    if partial:
        complete=set(counts[counts==9].index)
        pids=set(states.id)-set(states.loc[~states.index.isin(complete),'id'])
        scores=scores[scores.id.isin(pids)].copy()
    else:
        assert set(counts.index)==set(states.index) and counts.between(1,9).all()
    scores['state_valid']=scores.groupby('state_id').sanitize_ok.transform('all')
    if not partial:
        scores.to_csv(D/'pose_scores.csv',index=False)
        scores.loc[~scores.state_valid,['id','state_id']].drop_duplicates().to_csv(D/'invalid_states.csv',index=False)
    top=scores[scores.state_valid].sort_values(['CNNscore','state_id','pose'],ascending=[False,True,True]).drop_duplicates('id').sort_values('id')
    print('poses, states, representatives:',len(scores),scores.state_id.nunique(),len(top),flush=True)
    rec=Chem.MolFromPDBBlock((D/'complex_H_review.pdb').read_text(),sanitize=False,removeHs=False)
    pb=PoseBusters(config='dock',max_workers=0)
    checks=pd.read_csv(ROOT/'expanded_screen/inputs/posebusters_representatives.csv',nrows=0).loc[:,'mol_pred_loaded':'volume_overlap_with_waters'].columns.tolist()
    assert len(checks)==22
    import hashlib
    cache=D/'qc_cache'
    cache.mkdir(exist_ok=True)
    results=[]
    for r in top.itertuples():
        block=blocks[r.Index]
        path=cache/(r.state_id+'_'+hashlib.sha256(block).hexdigest()[:16]+'.json')
        if not path.exists():
            mol=next(Chem.ForwardSDMolSupplier(io.BytesIO(block),sanitize=False,removeHs=False))
            frame=pb.bust(mol_pred=mol,mol_cond=rec,full_report=True)
            flags=frame[checks]
            assert len(flags)==1 and flags.dtypes.eq(bool).all(),(r.state_id,flags.to_dict())
            path.write_text(flags.iloc[0].to_json())
        flags=json.loads(path.read_text())
        results.append(dict(id=r.id,state_id=r.state_id,all_22_pass=all(flags.values()),failed_checks='|'.join(k for k,v in flags.items() if not v),**flags))
    if not partial:
        assert len(results)==261
        pd.DataFrame(results).to_csv(D/'pose_qc.csv',index=False)
        (D/'representatives.sdf').write_bytes(b''.join(blocks[j] for j in top.index))
        top.to_csv(D/'representatives.csv',index=False)
        print('all checks passed:',sum(r['all_22_pass'] for r in results))
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--partial',action='store_true')
    process(parser.parse_args().partial)

