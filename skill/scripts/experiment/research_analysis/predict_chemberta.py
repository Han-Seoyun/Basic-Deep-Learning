import sys,os,time
from pathlib import Path
p=(Path(__file__).resolve().parents[4] / "experiment" / "research_analysis")
from local_runtime import prepend_vendor
prepend_vendor('transformer_deps');os.environ['TRANSFORMERS_OFFLINE']='1';os.environ['TOKENIZERS_PARALLELISM']='false'
import pandas as pd,numpy as np,torch,joblib
from transformers import AutoTokenizer,AutoModel
modeldir=p/'chemberta_model';tok=AutoTokenizer.from_pretrained(str(modeldir),local_files_only=True);model=AutoModel.from_pretrained(str(modeldir),local_files_only=True);device='cuda' if torch.cuda.is_available() else 'cpu';model.to(device).eval();reg=joblib.load(p/'chemberta_ridge.joblib');a=pd.read_csv(p/'candidate_uncertainty.csv');pvec=[];start=time.time()
with torch.inference_mode():
 for i in range(0,len(a),32):
  enc=tok(a.canonical_smiles.iloc[i:i+32].tolist(),return_tensors='pt',padding=True,truncation=True,max_length=512);enc={k:v.to(device) for k,v in enc.items()};h=model(**enc).last_hidden_state;m=enc['attention_mask'].unsqueeze(-1);x=((h*m).sum(1)/m.sum(1)).cpu().numpy();pvec.extend(reg.predict(x))
a['chemberta_pred_pIC50']=pvec;a['three_model_range']=a[['gnn_pIC50_mean','ecfp_extratrees_pIC50','chemberta_pred_pIC50']].max(axis=1)-a[['gnn_pIC50_mean','ecfp_extratrees_pIC50','chemberta_pred_pIC50']].min(axis=1);a.to_csv(p/'candidate_three_models.csv',index=False,encoding='utf-8-sig');print('predicted',len(a),'elapsed_seconds',time.time()-start)
