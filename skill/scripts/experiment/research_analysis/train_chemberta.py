import os,sys,time,json,hashlib,random
from pathlib import Path
p=(Path(__file__).resolve().parents[4] / "experiment" / "research_analysis")
from local_runtime import prepend_vendor
prepend_vendor('transformer_deps');os.environ['TRANSFORMERS_OFFLINE']='1';os.environ['HF_HUB_OFFLINE']='1';os.environ['TOKENIZERS_PARALLELISM']='false'
import numpy as np,pandas as pd,torch,joblib
from transformers import AutoTokenizer,AutoModel
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_squared_error,mean_absolute_error,r2_score
from scipy.stats import pearsonr,spearmanr
seed=42;random.seed(seed);np.random.seed(seed);torch.manual_seed(seed);t0=time.time(); root=p.parent; data=pd.read_csv(root/'training/DHODH_split.csv');modelpath=p/'chemberta_model';token=AutoTokenizer.from_pretrained(str(modelpath),local_files_only=True);model=AutoModel.from_pretrained(str(modelpath),local_files_only=True);device='cuda' if torch.cuda.is_available() else 'cpu';model.to(device).eval();emb=[];tic=time.time()
with torch.inference_mode():
 for i in range(0,len(data),32):
  v=token(data.canonical_smiles.iloc[i:i+32].tolist(),return_tensors='pt',padding=True,truncation=True,max_length=512);v={k:x.to(device) for k,x in v.items()};h=model(**v).last_hidden_state;mask=v['attention_mask'].unsqueeze(-1); emb.append(((h*mask).sum(1)/mask.sum(1)).cpu().numpy())
x=np.concatenate(emb);embedding_seconds=time.time()-tic; np.save(p/'chemberta_embeddings.npy',x); y=data.pIC50.to_numpy();tr=(data.split=='train').to_numpy();va=(data.split=='validation').to_numpy();te=(data.split=='test').to_numpy(); best=None;tic=time.time();records=[]
for alpha in [0.01,0.1,1,10,100,1000]:
 reg=Ridge(alpha=alpha).fit(x[tr],y[tr]); pred=reg.predict(x[va]);rmse=float(np.sqrt(mean_squared_error(y[va],pred)));records.append({'alpha':alpha,'validation_rmse':rmse})
 if best is None or rmse<best[0]:best=(rmse,alpha,reg)
train_seconds=time.time()-tic;reg=best[2];tic=time.time();pred=reg.predict(x);infer_seconds=time.time()-tic;data['chemberta_pred_pIC50']=pred;data.to_csv(p/'chemberta_predictions.csv',index=False,encoding='utf-8-sig');joblib.dump(reg,p/'chemberta_ridge.joblib');metrics={}
for split,idx in [('validation',va),('test',te)]:
 a=y[idx];z=pred[idx];metrics[split]={'n':int(idx.sum()),'rmse':float(np.sqrt(mean_squared_error(a,z))),'mae':float(mean_absolute_error(a,z)),'r2':float(r2_score(a,z)),'pearson':float(pearsonr(a,z).statistic),'spearman':float(spearmanr(a,z).statistic)}
out={'model':'DeepChem/ChemBERTa-77M-MLM','checkpoint_sha256':hashlib.sha256((modelpath/'pytorch_model.bin').read_bytes()).hexdigest(),'transformers':'4.46.3','torch':torch.__version__,'device':device,'seed':seed,'encoder':'frozen, attention-masked mean pooling','head':'Ridge trained train split only; alpha selected by validation RMSE','selected_alpha':best[1],'validation_search':records,'embedding_seconds':embedding_seconds,'head_training_seconds':train_seconds,'head_inference_seconds':infer_seconds,'encoder_parameters':sum(z.numel() for z in model.parameters()),'metrics':metrics,'total_seconds':time.time()-t0};(p/'chemberta_metrics.json').write_text(json.dumps(out,indent=2),encoding='utf-8');print(json.dumps(out,indent=2))
