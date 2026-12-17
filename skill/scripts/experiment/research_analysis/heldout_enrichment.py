import pandas as pd,numpy as np,json
from pathlib import Path
from sklearn.metrics import roc_auc_score,average_precision_score
from scipy.stats import spearmanr
p=(Path(__file__).resolve().parents[4] / "experiment" / "research_analysis");e=p.parent;base=pd.read_csv(e/'training/DHODH_predictions.csv');tr=pd.read_csv(p/'chemberta_predictions.csv');m=base.merge(tr[['chembl_id','chemberta_pred_pIC50']],on='chembl_id',validate='one_to_one'); t=m[m['split']=='test'].copy(); label=(t.pIC50>=6).astype(int).to_numpy(); out={}
for col in ['gnn_mean','ecfp_extratrees','chemberta_pred_pIC50']:
 s=t[col].to_numpy();order=np.argsort(-s); n=len(s);prev=label.mean(); vals={'auroc':float(roc_auc_score(label,s)),'auprc':float(average_precision_score(label,s)),'spearman':float(spearmanr(t.pIC50,s).statistic)}
 for frac in [.01,.05]:
  k=int(np.ceil(frac*n)); vals[f'ef_{int(frac*100)}pct']={'value':float(label[order[:k]].mean()/prev),'selected_count':k,'actives_in_selected':int(label[order[:k]].sum())}
 out[col]=vals
out={'scope':'held-out scaffold test from same ChEMBL source; not independent external validation','label':'pIC50 >= 6; below threshold is lower measured activity, not presumed inactive','n':len(t),'positive_count':int(label.sum()),'results':out};(p/'heldout_enrichment.json').write_text(json.dumps(out,indent=2),encoding='utf-8');print(json.dumps(out,indent=2))
