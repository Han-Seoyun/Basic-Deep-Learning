"""Benchmark frozen DHODH models on the identical held-out compounds."""
from __future__ import annotations
import argparse, datetime, hashlib, importlib.metadata, json, os, platform, statistics, subprocess, sys, threading, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]
RUNTIME = os.environ.get("DHODH_LOCAL_RUNTIME", "").strip()
VENDOR = Path(RUNTIME).expanduser().resolve() / "transformer_deps" if RUNTIME else None
if VENDOR and VENDOR.is_dir(): sys.path.insert(0, str(VENDOR))
os.environ.setdefault("DGLBACKEND", "pytorch")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import joblib, numpy as np, pandas as pd, psutil, torch
from rdkit import Chem, rdBase
from rdkit.Chem import rdFingerprintGenerator
from sklearn.metrics import mean_squared_error

def sha256(path):
    with Path(path).open("rb") as f: return hashlib.file_digest(f, "sha256").hexdigest()

class PeakRSS:
    def __init__(self):
        self.p=psutil.Process(); self.start=self.p.memory_info().rss; self.peak=self.start
        self.stop=threading.Event(); self.thread=threading.Thread(target=self.sample,daemon=True)
    def sample(self):
        while not self.stop.wait(.005): self.peak=max(self.peak,self.p.memory_info().rss)
    def __enter__(self): self.thread.start(); return self
    def __exit__(self,*_):
        self.stop.set(); self.thread.join(); self.peak=max(self.peak,self.p.memory_info().rss)

def sync(device):
    if device=="cuda": torch.cuda.synchronize()

def gpu_system_sample():
    try:
        raw=subprocess.check_output(['nvidia-smi','--query-gpu=utilization.gpu,memory.used','--format=csv,noheader,nounits'],text=True).strip().split(',')
        return {'utilization_percent':int(raw[0]),'memory_used_mib':int(raw[1])}
    except (OSError,subprocess.SubprocessError,ValueError): return None

def measured(fn,device):
    sync(device); w,c=time.perf_counter(),time.process_time()
    with PeakRSS() as peak: value=fn(); sync(device)
    return value,time.perf_counter()-w,time.process_time()-c,peak.peak

def repeats(fn,device,n=3):
    rows=[]; last=None
    for i in range(n):
        rss_before=psutil.Process().memory_info().rss
        cuda_before=int(torch.cuda.memory_allocated()) if device=='cuda' else 0
        if device=="cuda": torch.cuda.reset_peak_memory_stats()
        last,w,c,r=measured(fn,device)
        rows.append({"repeat":i+1,"wall_seconds":w,"process_cpu_seconds":c,"peak_rss_bytes":r,
                     "rss_before_bytes":rss_before,"peak_rss_delta_bytes":max(0,r-rss_before),
                     "peak_cuda_allocated_bytes":int(torch.cuda.max_memory_allocated()) if device=="cuda" else 0,
                     "cuda_allocated_before_bytes":cuda_before,
                     "peak_cuda_delta_bytes":max(0,int(torch.cuda.max_memory_allocated())-cuda_before) if device=="cuda" else 0})
    return np.asarray(last),rows

def result(name,device,y,pred,load,feat,warm,rows,checkpoint,capacity,capacity_unit='model_parameters'):
    times=[r["wall_seconds"] for r in rows]
    return {"model":name,"device":device,"n":len(y),"checkpoint":Path(checkpoint).relative_to(ROOT).as_posix(),
            "checkpoint_sha256":sha256(checkpoint),"capacity_value":int(capacity),"capacity_unit":capacity_unit,"load_seconds":load,
            "featurization_seconds":feat,"warmup_seconds":warm,"inference_repetitions":rows,
            "inference_median_seconds":statistics.median(times),
            "throughput_median_molecules_per_second":len(y)/statistics.median(times),
            "peak_rss_mib":max(r["peak_rss_bytes"] for r in rows)/2**20,
            "peak_rss_delta_mib":max(r["peak_rss_delta_bytes"] for r in rows)/2**20,
            "peak_cuda_allocated_mib":max(r["peak_cuda_allocated_bytes"] for r in rows)/2**20,
            "peak_cuda_delta_mib":max(r["peak_cuda_delta_bytes"] for r in rows)/2**20,
            "rmse":float(mean_squared_error(y,pred)**.5),
            "prediction_sha256":hashlib.sha256(np.asarray(pred,dtype="<f8").tobytes()).hexdigest()}

def attentivefp(smiles,y,device):
    import dgl
    from dgllife.model import AttentiveFPPredictor
    from dgllife.utils import AttentiveFPAtomFeaturizer,AttentiveFPBondFeaturizer,smiles_to_bigraph
    atom,bond=AttentiveFPAtomFeaturizer(),AttentiveFPBondFeaturizer(); t=time.perf_counter()
    graphs=[smiles_to_bigraph(s,node_featurizer=atom,edge_featurizer=bond,add_self_loop=False) for s in smiles]
    feat=time.perf_counter()-t; paths=[ROOT/f"experiment/models/attentivefp_seed{s}.pt" for s in (17,29,43)]
    t=time.perf_counter(); models=[]
    for path in paths:
        m=AttentiveFPPredictor(atom.feat_size(),bond.feat_size(),2,2,64,1,.15)
        m.load_state_dict(torch.load(path,map_location=device,weights_only=True)); models.append(m.to(device).eval())
    load=time.perf_counter()-t; cfg=json.loads((ROOT/"experiment/models/gnn_config.json").read_text())
    def infer(subset=graphs):
        out=[]
        with torch.inference_mode():
            for m in models:
                vals=[]
                for start in range(0,len(subset),64):
                    g=dgl.batch(subset[start:start+64]).to(device)
                    vals.append(m(g,g.ndata['h'],g.edata['e']).flatten().cpu())
                out.append(torch.cat(vals).numpy()*cfg['label_sd_train']+cfg['label_mean_train'])
        return np.mean(out,axis=0)
    _,warm,_,_=measured(infer,device); pred,rows=repeats(infer,device)
    r=result("AttentiveFP ensemble (3 seeds)",device,y,pred,load,feat,warm,rows,paths[0],
             sum(p.numel() for m in models for p in m.parameters()))
    r['checkpoint_sha256_all']={p.name:sha256(p) for p in paths}; return r

def extratrees(smiles,y):
    path=ROOT/"experiment/models/ecfp_extratrees.joblib"; t=time.perf_counter(); m=joblib.load(path); load=time.perf_counter()-t
    gen=rdFingerprintGenerator.GetMorganGenerator(radius=2,fpSize=2048); t=time.perf_counter()
    X=np.stack([gen.GetFingerprintAsNumPy(Chem.MolFromSmiles(s)) for s in smiles]); feat=time.perf_counter()-t
    _,warm,_,_=measured(lambda:m.predict(X),"cpu"); pred,rows=repeats(lambda:m.predict(X),"cpu")
    return result("ECFP ExtraTrees","cpu",y,pred,load,feat,warm,rows,path,sum(t.tree_.node_count for t in m.estimators_),'tree_nodes')

def chemberta(smiles,y,device):
    from transformers import AutoModel,AutoTokenizer
    folder=ROOT/"experiment/research_analysis/chemberta_model"; headpath=ROOT/"experiment/research_analysis/chemberta_ridge.joblib"
    t=time.perf_counter(); tok=AutoTokenizer.from_pretrained(str(folder),local_files_only=True)
    model=AutoModel.from_pretrained(str(folder),local_files_only=True).to(device).eval(); head=joblib.load(headpath); load=time.perf_counter()-t
    t=time.perf_counter(); batches=[]
    for start in range(0,len(smiles),32):
        batches.append(tok(smiles[start:start+32],return_tensors='pt',padding=True,truncation=True,max_length=512))
    feat=time.perf_counter()-t
    def infer(active=batches):
        emb=[]
        with torch.inference_mode():
            for b in active:
                b={k:v.to(device) for k,v in b.items()}; h=model(**b).last_hidden_state; mask=b['attention_mask'].unsqueeze(-1)
                emb.append(((h*mask).sum(1)/mask.sum(1)).cpu().numpy())
        return head.predict(np.concatenate(emb))
    _,warm,_,_=measured(infer,device); pred,rows=repeats(infer,device)
    r=result("Frozen ChemBERTa + Ridge",device,y,pred,load,feat,warm,rows,folder/'pytorch_model.bin',sum(p.numel() for p in model.parameters()))
    r['head_checkpoint']=headpath.relative_to(ROOT).as_posix(); r['head_checkpoint_sha256']=sha256(headpath); return r

def chemprop_model(smiles,y,device):
    import lightning.pytorch as pl
    from chemprop import data,featurizers
    from chemprop.models.utils import load_model
    path=ROOT/"experiment/research_analysis/chemprop_run/model_0/best.pt"
    t=time.perf_counter(); model=load_model(path).to(device).eval(); load=time.perf_counter()-t
    t=time.perf_counter(); points=[data.MoleculeDatapoint.from_smi(s) for s in smiles]
    dataset=data.MoleculeDataset(points,featurizers.SimpleMoleculeMolGraphFeaturizer())
    dataset.cache=True
    loader=data.build_dataloader(dataset,batch_size=64,num_workers=0,shuffle=False); feat=time.perf_counter()-t
    trainer=pl.Trainer(logger=False,enable_progress_bar=False,accelerator=device,devices=1)
    def infer(active=loader): return torch.cat(trainer.predict(model,active)).detach().cpu().numpy().reshape(-1)
    _,warm,_,_=measured(infer,device); pred,rows=repeats(infer,device)
    return result("Chemprop D-MPNN",device,y,pred,load,feat,warm,rows,path,sum(p.numel() for p in model.parameters()))

def main():
    a=argparse.ArgumentParser(); a.add_argument('--model',choices=['attentivefp','extratrees','chemberta','chemprop'],required=True)
    a.add_argument('--device',choices=['cpu','cuda'],required=True); a.add_argument('--output',type=Path,required=True); x=a.parse_args()
    if x.device=='cuda' and not torch.cuda.is_available(): raise SystemExit('CUDA unavailable')
    if x.model=='extratrees' and x.device!='cpu': raise SystemExit('ExtraTrees is CPU-only')
    torch.set_num_threads(2); df=pd.read_csv(ROOT/'experiment/training/DHODH_split.csv').query("split=='test'").copy()
    smiles,y=df.canonical_smiles.tolist(),df.pIC50.to_numpy(float)
    fn={'attentivefp':attentivefp,'extratrees':extratrees,'chemberta':chemberta,'chemprop':chemprop_model}[x.model]
    started=datetime.datetime.now(datetime.timezone.utc).isoformat(); gpu_before=gpu_system_sample()
    r=fn(smiles,y) if x.model=='extratrees' else fn(smiles,y,x.device)
    r['started_utc']=started; r['finished_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat()
    r['system_gpu_before']=gpu_before; r['system_gpu_after']=gpu_system_sample()
    r['test_ids_sha256']=hashlib.sha256('\n'.join(df.chembl_id).encode()).hexdigest()
    packages={}
    for name in ['dgl','dgllife','transformers','chemprop','scikit-learn','psutil']:
        try: packages[name]=importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError: pass
    r['environment']={'python':sys.version.split()[0],'platform':platform.platform(),'torch':torch.__version__,'cuda_runtime':torch.version.cuda,
                      'gpu':torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,'rdkit':rdBase.rdkitVersion,
                      'packages':packages,'torch_threads':torch.get_num_threads(),'batch_size':64,'warmup_full_sets':1,'full_repetitions':3}
    x.output.write_text(json.dumps(r,indent=2),encoding='utf-8'); print(json.dumps(r,indent=2))
if __name__=='__main__': main()
