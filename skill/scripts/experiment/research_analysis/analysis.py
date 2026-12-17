import numpy as np,pandas as pd,json,time
from pathlib import Path
from scipy.stats import pearsonr,spearmanr
from sklearn.metrics import mean_squared_error,mean_absolute_error,r2_score
d=(Path(__file__).resolve().parents[4] / "experiment" / "research_analysis");e=d.parent;start=time.time()
y=pd.read_csv(e/'training/DHODH_predictions.csv'); test=y[y['split']=='test']; metrics={}
for model in ['gnn_mean','ecfp_extratrees']:
 t=test[['pIC50',model]].dropna(); a=t.pIC50.to_numpy(); z=t[model].to_numpy();metrics[model]={'n':len(t),'rmse':float(np.sqrt(mean_squared_error(a,z))),'mae':float(mean_absolute_error(a,z)),'r2':float(r2_score(a,z)),'pearson':float(pearsonr(a,z).statistic),'spearman':float(spearmanr(a,z).statistic)}
test=test.copy();test['gnn_abs_error']=abs(test.gnn_mean-test.pIC50);test['ecfp_abs_error']=abs(test.ecfp_extratrees-test.pIC50);test['model_disagreement']=abs(test.gnn_mean-test.ecfp_extratrees);test.to_csv(d/'baseline_test_residuals.csv',index=False,encoding='utf-8-sig')
metrics['gnn_seed_sd_note']='Seed disagreement is not calibrated uncertainty';metrics['elapsed_seconds']=time.time()-start;(d/'baseline_metrics.json').write_text(json.dumps(metrics,indent=2),encoding='utf-8')
par=pd.read_csv(e/'integrity_20261213/parent_scores_valid.csv'); meta=pd.read_csv(e.parent/'experiment/expanded_screen/inputs/verified_parents.csv'); par=par.merge(meta[['id','gnn_seed_sd','nearest_train_tanimoto','model_gap']],on='id',how='left',validate='one_to_one');par['domain_flag_ge_0_4']=par.nearest_train_tanimoto>=0.4;par['model_disagreement']=abs(par.gnn_pIC50_mean-par.ecfp_extratrees_pIC50);par.to_csv(d/'candidate_uncertainty.csv',index=False,encoding='utf-8-sig')
scenarios={'activity':['gnn_pIC50_mean'],'activity_docking':['gnn_pIC50_mean','best_CNNaffinity'],'activity_admet':['gnn_pIC50_mean','Solubility_AqSolDB','AMES','hERG','DILI'],'activity_docking_admet':['gnn_pIC50_mean','best_CNNaffinity','Solubility_AqSolDB','AMES','hERG','DILI']}; neg={'AMES','hERG','DILI'}; fronts={}
for name,cols in scenarios.items():
 x=par[cols].to_numpy(float)*np.array([-1 if c in neg else 1 for c in cols]); front=np.ones(len(x),bool)
 for i in range(len(x)):front[i]=not np.any(np.all(x>=x[i],axis=1)&np.any(x>x[i],axis=1))
 par['front_'+name]=front; fronts[name]=int(front.sum())
base=par['front_activity_docking_admet']; par['domain_and_agreement']=par.domain_flag_ge_0_4 & (par.model_disagreement<=1.5); fronts['full_objective_front_with_domain_and_agreement']=int((base & par.domain_and_agreement).sum());par.to_csv(d/'pareto_scenarios.csv',index=False,encoding='utf-8-sig');(d/'pareto_scenarios.json').write_text(json.dumps({'front_counts':fronts,'n':len(par),'directions':'maximize pIC50, CNNaffinity, logS; minimize Ames, hERG, DILI','domain_threshold':'Tanimoto >= 0.4 heuristic, not validated','model_gap_threshold':'<=1.5 pIC50 inherited prior filter, heuristic','warning':'initial selection already filtered; no PoseBusters gate or experimental binding affinity'},indent=2),encoding='utf-8');print(json.dumps({'metrics':metrics,'front_counts':fronts},indent=2))
