import sys,os,time,json
from pathlib import Path
p=(Path(__file__).resolve().parents[4] / "experiment" / "research_analysis")
from local_runtime import prepend_vendor
prepend_vendor('transformer_deps');os.environ['TRANSFORMERS_OFFLINE']='1';os.environ['TOKENIZERS_PARALLELISM']='false'
import pandas as pd,numpy as np,torch,joblib
from transformers import AutoTokenizer,AutoModel
from rdkit import Chem,DataStructs
from rdkit.Chem import rdFingerprintGenerator
modeldir=p/'chemberta_model';tok=AutoTokenizer.from_pretrained(str(modeldir),local_files_only=True);model=AutoModel.from_pretrained(str(modeldir),local_files_only=True);device='cuda' if torch.cuda.is_available() else 'cpu';model.to(device).eval();reg=joblib.load(p/'chemberta_ridge.joblib');a=pd.read_csv(p.parent/'generated/generated_unique.csv');gen=rdFingerprintGenerator.GetMorganGenerator(radius=2,fpSize=2048);train=pd.read_csv(p.parent/'training/DHODH_split.csv').query("split == 'train'");trainfp=[gen.GetFingerprint(Chem.MolFromSmiles(s)) for s in train.canonical_smiles];pred=[];start=time.time()
with torch.inference_mode():
 for i in range(0,len(a),32):
  enc=tok(a.smiles.iloc[i:i+32].tolist(),return_tensors='pt',padding=True,truncation=True,max_length=512);enc={k:v.to(device) for k,v in enc.items()};h=model(**enc).last_hidden_state;m=enc['attention_mask'].unsqueeze(-1);pred.extend(reg.predict(((h*m).sum(1)/m.sum(1)).cpu().numpy()))
a['chemberta_pred_pIC50']=pred
a['nearest_train_tanimoto']=[max(DataStructs.BulkTanimotoSimilarity(gen.GetFingerprint(Chem.MolFromSmiles(s)),trainfp)) for s in a.smiles]
a.to_csv(p/'reinvent_chemberta_predictions.csv',index=False)
(p/'reinvent_chemberta_inference.json').write_text(json.dumps({'count':len(a),'device':device,'elapsed_seconds':time.time()-start,'interpretation':'Prediction only; no experimental validation and similarity is an uncalibrated domain proxy.'},indent=2),encoding='utf-8');print(len(a))
