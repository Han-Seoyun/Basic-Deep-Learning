import argparse,json,time
from pathlib import Path
import numpy as np,pandas as pd,torch,joblib
from rdkit import Chem,DataStructs,RDLogger
from rdkit.Chem import rdFingerprintGenerator
from rdkit.Chem.Scaffolds import MurckoScaffold
from train_gnn import graph,model,predict,ROOT
RDLogger.DisableLog('rdApp.*')
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--generated',action='store_true');args=ap.parse_args();start=time.time()
 cfg=json.loads((ROOT/'models/gnn_config.json').read_text());train=pd.read_csv(ROOT/'training/DHODH_split.csv');train=train[train.split=='train'];known=set()
 for a in json.loads((ROOT/'raw/dhodh_activity.json').read_text()):
  m=Chem.MolFromSmiles(a.get('canonical_smiles') or '')
  if m and m.GetNumAtoms():known.add(Chem.MolToSmiles(m,isomericSmiles=True))
 if args.generated:
  df=pd.read_csv(ROOT/'generated/admet/predictions.csv');df=df[df.status=='ok'].copy()
  df=df[df.molecular_weight.between(150,550)&df.logP.between(-1,5)&(df.hydrogen_bond_acceptors<=10)&(df.hydrogen_bond_donors<=5)&(df.tpsa<=140)&(df.PAINS_alert==0)&(df.Solubility_AqSolDB>=-5)&(df.AMES<.5)&(df.hERG<.5)&(df.DILI<.7)]
  df['chembl_id']=df.generated_id;df['source']='REINVENT';name='generated'
  gen=pd.read_csv(ROOT/'generated/generated_unique.csv');df=df.merge(gen[['smiles','absent_from_chembl37_valid_canonical']],on='smiles',how='left')
 else:
  df=pd.read_csv(ROOT/'screening/admet_pass_sample_30000.csv');df['source']='ChEMBL37';name='chembl'
 before=len(df);df=df.drop_duplicates('canonical_smiles').copy();df=df[~df.canonical_smiles.str.contains('.',regex=False)].copy();unique=len(df)
 df['known_dhodh_any_activity']=df.canonical_smiles.isin(known)
 fpgen=rdFingerprintGenerator.GetMorganGenerator(radius=2,fpSize=2048);trainfps=[fpgen.GetFingerprint(Chem.MolFromSmiles(s)) for s in train.canonical_smiles]
 models=[]
 for seed in cfg['seeds']:
  m=model();m.load_state_dict(torch.load(ROOT/f'models/attentivefp_seed{seed}.pt',map_location='cpu',weights_only=True));m.eval();models.append(m)
 baseline=joblib.load(ROOT/'models/ecfp_extratrees.joblib');outs=[];failures=[]
 for k in range(0,len(df),256):
  block=df.iloc[k:k+256].copy();graphs=[];fps=[];sc=[];sims=[];indices=[]
  for i,r in block.iterrows():
   try:
    mol=Chem.MolFromSmiles(r.canonical_smiles);g=graph(r.canonical_smiles)
    if g is None or g.num_edges()==0:raise ValueError('empty graph')
    f=fpgen.GetFingerprint(mol);s=MurckoScaffold.MurckoScaffoldSmiles(mol=mol,includeChirality=False) or '__acyclic__'
    fps.append(fpgen.GetFingerprintAsNumPy(mol));sc.append(s);sims.append(max(DataStructs.BulkTanimotoSimilarity(f,trainfps)));graphs.append(g);indices.append(i)
   except Exception as e:failures.append({'id':r.chembl_id,'error':str(e)})
  if not graphs:continue
  block=block.loc[indices];p=np.stack([predict(m,graphs)*cfg['label_sd_train']+cfg['label_mean_train'] for m in models]);block['gnn_pIC50_mean']=p.mean(axis=0);block['gnn_seed_sd']=p.std(axis=0);block['ranking_score']=p.mean(axis=0)-p.std(axis=0);block['ecfp_extratrees_pIC50']=baseline.predict(np.stack(fps));block['scaffold']=sc;block['nearest_train_tanimoto']=sims
  outs.append(block)
  if k%2560==0:print(name,k,'/',len(df),round(time.time()-start),flush=True)
 (ROOT/f'screening/{name}_graph_failures.json').write_text(json.dumps(failures))
 if not outs:raise RuntimeError('All graphs failed; inspect graph_failures.json')
 out=pd.concat(outs).sort_values(['ranking_score','chembl_id'],ascending=[False,True]);out.to_csv(ROOT/f'screening/{name}_gnn_predictions.csv',index=False)
 summary={'source':name,'input_rows':before,'unique_single_fragment':unique,'predicted_rows':len(out),'scaffolds':out.scaffold.nunique(),'known_dhodh_any_activity':int(out.known_dhodh_any_activity.sum()),'failed':len(failures),'seconds':time.time()-start,'ranking':'mean pIC50 minus seed standard deviation; heuristic not calibrated confidence bound','all_models_trained_on':'training split only; validation selects checkpoint; test untouched','nearest_training_similarity_definition':'Morgan radius 2 2048 bit Tanimoto; not a validated applicability-domain cutoff'}
 (ROOT/f'screening/{name}_prediction_summary.json').write_text(json.dumps(summary,indent=2));(ROOT/f'screening/{name}_graph_failures.json').write_text(json.dumps(failures));print(summary,flush=True)
if __name__=='__main__':main()
