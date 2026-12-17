"""Align compact continuous filter inputs against every archived decision. Rebuild only with --extract."""
from pathlib import Path
import argparse, json, sys
import pandas as pd
import numpy as np
E=Path(__file__).resolve().parents[2]/"experiment"
F=E/"expanded_screen/filters"
D=E/"numeric_replay"
sys.path.insert(0,str(Path(__file__).resolve().parent/"experiment/expanded_screen/filters"))
from extract_filter_flags import PROPERTIES, digest, masks
KEYS=list(PROPERTIES[:5])+['Solubility_AqSolDB','AMES','hERG','DILI']
CFG=json.loads((F/'config.json').read_bytes())

def extract(chembl):
    D.mkdir(exist_ok=True)
    meta=json.loads((F/'source_provenance.json').read_bytes())
    labels=pd.read_csv(F/'filter_flags.csv.gz')
    start=0
    parts=[]
    for src,path,idcol in zip(meta['sources'],[chembl,E/'generated/admet/predictions.csv'],['chembl_id','generated_id']):
        if digest(path)!=src['sha256']:
            raise ValueError('Source changed: '+src['source'])
        for frame in pd.read_csv(path,usecols=['row_id',idcol,'status',*PROPERTIES],chunksize=250000):
            ref=labels.iloc[start:start+len(frame)]
            if not (np.array_equal(frame[idcol],ref.id) and np.array_equal(frame.row_id,ref.row_id)
                    and ref.source.eq(src['source']).all() and np.array_equal(masks(frame,CFG),ref.filter_mask)):
                raise ValueError('Source/decision mismatch at '+str(start))
            out=D/f'part_{len(parts):02d}.npz'
            np.savez_compressed(out,**{c:frame[c].to_numpy(dtype='float64') for c in KEYS},
                                ok=frame.status.eq('ok').to_numpy(),complete=np.isfinite(frame[list(PROPERTIES)].to_numpy(float)).all(axis=1))
            parts.append(dict(file=out.name,first_index=start,n=len(frame),sha256=digest(out)))
            start+=len(frame)
            print(start,flush=True)
    if start!=len(labels):
        raise ValueError('Missing source rows')
    (D/'index.json').write_text(json.dumps(dict(parts=parts,sources=meta['sources'],row_key_sha256=digest(F/'filter_flags.csv.gz'),values=KEYS),indent=2))

def replay():
    meta=json.loads((D/'index.json').read_bytes())
    if digest(F/'filter_flags.csv.gz')!=meta['row_key_sha256']:
        raise ValueError('Row key changed')
    ref=pd.read_csv(F/'filter_flags.csv.gz',usecols=['filter_mask']).filter_mask.to_numpy()
    pos=0
    for part in meta['parts']:
        p=D/part['file']
        if digest(p)!=part['sha256'] or pos!=part['first_index']:
            raise ValueError('Numeric archive changed')
        with np.load(p,allow_pickle=False) as data:
            x=pd.DataFrame({k:data[k] for k in KEYS})
            x['status']=np.where(data['ok'],'ok','failed')
            # Only the joint availability of non-gating annotations is needed.
            for k in set(PROPERTIES)-set(KEYS):
                x[k]=np.where(data['complete'],0.,np.nan)
        if len(x)!=part['n'] or not np.array_equal(masks(x,CFG),ref[pos:pos+len(x)]):
            raise ValueError(f'Numeric threshold mismatch at {pos}')
        pos+=len(x)
    if pos!=len(ref) or pos!=2899766:
        raise ValueError('Numeric archive incomplete')
    print('Recomputed numeric ADMET gate masks:',pos)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--extract',type=Path,help='full ChEMBL ADMET predictions.csv, for archive rebuilding only')
    args=ap.parse_args()
    if args.extract:
        extract(args.extract)
    replay()