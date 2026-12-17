"""Target-specific AttentiveFP with scaffold-disjoint validation and held-out test."""
import os
os.environ['DGLBACKEND']='pytorch'
import json,time,random,copy,hashlib
from pathlib import Path
import numpy as np,pandas as pd,torch,dgl
from torch.utils.data import DataLoader
from dgllife.utils import smiles_to_bigraph,AttentiveFPAtomFeaturizer,AttentiveFPBondFeaturizer
from dgllife.model import AttentiveFPPredictor
from sklearn.model_selection import GroupShuffleSplit
from sklearn.metrics import mean_absolute_error,mean_squared_error,r2_score,roc_auc_score
from sklearn.ensemble import ExtraTreesRegressor
from scipy.stats import spearmanr
from rdkit import Chem
from rdkit.Chem import rdFingerprintGenerator
ROOT=Path.cwd().resolve()/'experiment'
torch.set_num_threads(2)
ATOM=AttentiveFPAtomFeaturizer();BOND=AttentiveFPBondFeaturizer()
def graph(s):return smiles_to_bigraph(s,node_featurizer=ATOM,edge_featurizer=BOND,add_self_loop=False)
def model():return AttentiveFPPredictor(node_feat_size=ATOM.feat_size(),edge_feat_size=BOND.feat_size(),num_layers=2,num_timesteps=2,graph_feat_size=64,n_tasks=1,dropout=.15)
def collate(rows):
 gs,ys=zip(*rows);return dgl.batch(gs),torch.tensor(ys,dtype=torch.float32)
def predict(m,gs):
 m.eval();out=[]
 with torch.no_grad():
  for start in range(0,len(gs),64):
   g=dgl.batch(gs[start:start+64]);out.extend(m(g,g.ndata['h'],g.edata['e']).flatten().tolist())
 return np.array(out)
def metrics(y,p):
 out={'n':len(y),'MAE':mean_absolute_error(y,p),'RMSE':float(np.sqrt(mean_squared_error(y,p))),'R2':r2_score(y,p),'Spearman':float(spearmanr(y,p).statistic) if np.std(p)>0 else None}
 if len(np.unique(y>=6))==2:out['AUROC_IC50_le1uM']=roc_auc_score(y>=6,p)
 return out

def main():
 start=time.time();df=pd.read_csv(ROOT/'training/DHODH_curated.csv');idx=np.arange(len(df))
 tr,other=next(GroupShuffleSplit(n_splits=1,test_size=.3,random_state=20261116).split(idx,groups=df.scaffold))
 va0,te0=next(GroupShuffleSplit(n_splits=1,test_size=.5,random_state=20261117).split(other,groups=df.scaffold.iloc[other]));va,te=other[va0],other[te0]
 df['split']='train';df.loc[va,'split']='validation';df.loc[te,'split']='test'
 for a,b in [(tr,va),(tr,te),(va,te)]:assert not set(df.scaffold.iloc[a])&set(df.scaffold.iloc[b])
 df.to_csv(ROOT/'training/DHODH_split.csv',index=False)
 gs=[graph(s) for s in df.canonical_smiles];y=df.pIC50.to_numpy();mu=float(y[tr].mean());sd=float(y[tr].std());target=(y-mu)/sd
 cfg={'architecture':'DGL-LifeSci AttentiveFPPredictor','num_layers':2,'num_timesteps':2,'graph_feat_size':64,'dropout':.15,'seeds':[17,29,43],'device':'cpu','torch_threads':2,'batch_size':64,'max_epochs':60,'patience':10,'optimizer':'Adam','lr':.001,'weight_decay':1e-5,'label_mean_train':mu,'label_sd_train':sd,'split_seed':20261116,'split_counts':df.split.value_counts().to_dict(),'selection':'lowest validation RMSE; test set never selects checkpoints','label':'median exact biochemical IC50 transformed to pIC50; conflicts >1 log removed','input_sha256':hashlib.sha256((ROOT/'training/DHODH_curated.csv').read_bytes()).hexdigest()}
 (ROOT/'models/gnn_config.json').write_text(json.dumps(cfg,indent=2))
 allpred=[];history=[];results={}
 for seed in cfg['seeds']:
  torch.manual_seed(seed);np.random.seed(seed);random.seed(seed);dgl.seed(seed)
  m=model();opt=torch.optim.Adam(m.parameters(),lr=.001,weight_decay=1e-5)
  loader=DataLoader([(gs[i],target[i]) for i in tr],batch_size=64,shuffle=True,collate_fn=collate)
  best=float('inf');bad=0;best_state=None
  for epoch in range(1,61):
   m.train();losses=[]
   for g,t in loader:
    opt.zero_grad();p=m(g,g.ndata['h'],g.edata['e']).flatten();loss=torch.nn.functional.mse_loss(p,t);loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),5);opt.step();losses.append(loss.item())
   pv=predict(m,[gs[i] for i in va])*sd+mu;rmse=np.sqrt(mean_squared_error(y[va],pv));history.append({'seed':seed,'epoch':epoch,'train_scaled_MSE':np.mean(losses),'validation_RMSE':rmse})
   if rmse<best-1e-4:best=rmse;bad=0;best_state=copy.deepcopy(m.state_dict());best_epoch=epoch
   else:bad+=1
   if epoch%5==0:print('seed',seed,'epoch',epoch,'val_RMSE',round(rmse,3),'sec',round(time.time()-start),flush=True)
   if bad>=10:break
  m.load_state_dict(best_state);torch.save(best_state,ROOT/f'models/attentivefp_seed{seed}.pt');pred=predict(m,gs)*sd+mu;allpred.append(pred);df[f'gnn_seed{seed}']=pred
  results[str(seed)]={'best_epoch':best_epoch,'validation':metrics(y[va],pred[va]),'test':metrics(y[te],pred[te])}
 df['gnn_mean']=np.mean(allpred,axis=0);df['gnn_std']=np.std(allpred,axis=0)
 # Strong conventional baseline provides context for whether GNN adds value.
 fp=rdFingerprintGenerator.GetMorganGenerator(radius=2,fpSize=2048)
 X=np.stack([fp.GetFingerprintAsNumPy(Chem.MolFromSmiles(s)) for s in df.canonical_smiles])
 rf=ExtraTreesRegressor(n_estimators=300,min_samples_leaf=2,max_features=.5,random_state=17,n_jobs=2);rf.fit(X[tr],y[tr]);df['ecfp_extratrees']=rf.predict(X)
 import joblib
 joblib.dump(rf,ROOT/'models/ecfp_extratrees.joblib')
 results['ensemble']={'validation':metrics(y[va],df.gnn_mean.to_numpy()[va]),'test':metrics(y[te],df.gnn_mean.to_numpy()[te])};results['ECFP_ExtraTrees']={'validation':metrics(y[va],df.ecfp_extratrees.to_numpy()[va]),'test':metrics(y[te],df.ecfp_extratrees.to_numpy()[te])};results['mean_baseline_test']=metrics(y[te],np.full(len(te),mu));results['seconds']=time.time()-start
 results['limits']=['Single scaffold split; seed ensemble is not independent test replication','Cross-assay biochemical IC50 heterogeneity remains','No clinical activity or selectivity validation','Screening molecules similar to training data may be within-domain; low similarity is extrapolation','ADMET training-set overlap is unknown; no claim of independent ADMET validation']
 df.to_csv(ROOT/'training/DHODH_predictions.csv',index=False);pd.DataFrame(history).to_csv(ROOT/'training/learning_curves.csv',index=False);(ROOT/'training/metrics.json').write_text(json.dumps(results,indent=2));print(json.dumps(results,indent=2),flush=True)
if __name__=='__main__':main()
