import pandas as pd,numpy as np,json,time
from pathlib import Path
p=(Path(__file__).resolve().parents[4] / "experiment" / "integrity_20261213"); start=time.time(); df=pd.read_csv(p/'parent_scores_valid.csv'); cols=['gnn_pIC50_mean','best_CNNaffinity','Solubility_AqSolDB','AMES','hERG','DILI']; mask=np.isfinite(df[cols].apply(pd.to_numeric,errors='coerce')).all(axis=1); a=df.loc[mask].copy(); x=a[cols].to_numpy(float)*np.array([1,1,1,-1,-1,-1]); remaining=np.arange(len(x)); ranks=np.zeros(len(x),int); rank=0
while len(remaining):
 rank+=1; v=x[remaining]; dominated=np.zeros(len(v),bool)
 for i in range(len(v)):
  dominated[i]=np.any(np.all(v>=v[i],axis=1)&np.any(v>v[i],axis=1))
 front=remaining[~dominated]; ranks[front]=rank; remaining=remaining[dominated]
a['pareto_rank']=ranks;a.to_csv(p/'pareto_exploratory.csv',index=False,encoding='utf-8-sig'); corr=a[cols].corr(method='spearman');corr.to_csv(p/'objective_spearman.csv'); (p/'pareto_config.json').write_text(json.dumps({'scope':'exploratory analysis of prefiltered 2507 ChEMBL/REINVENT parents, not independent validation','objectives':cols,'directions':['max','max','max','min','min','min'],'risk':'CNNaffinity and gnn predictions are not measured potency; correlated ADMET predictions and uncertainty remain; best state by CNNscore biased','n_input':len(df),'n_complete':len(a),'n_incomplete':int((~mask).sum()),'n_front':int((ranks==1).sum()),'rank_counts':{str(i):int((ranks==i).sum()) for i in np.unique(ranks)},'elapsed_seconds':time.time()-start},indent=2),encoding='utf-8');print((p/'pareto_config.json').read_text())
