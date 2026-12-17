import json, hashlib
from pathlib import Path
import numpy as np,pandas as pd
from scipy.stats import pearsonr,spearmanr
from sklearn.metrics import mean_squared_error,mean_absolute_error,r2_score
p=(Path(__file__).resolve().parents[4] / "experiment" / "research_analysis")
orig=pd.read_csv(p.parent/'training/DHODH_split.csv')
split=json.loads((p/'chemprop_run/splits.json').read_text())[0]
for k,s in [('train','train'),('val','validation'),('test','test')]:
 assert set(split[k])==set(np.where(orig.split==s)[0])
test=orig.iloc[split['test']].reset_index(drop=True)
pred=pd.read_csv(p/'chemprop_run/model_0/test_predictions.csv')
assert (test.canonical_smiles==pred.canonical_smiles).all()
test['chemprop_pred_pIC50']=pred.pIC50;test['residual']=test.chemprop_pred_pIC50-test.pIC50
test.to_csv(p/'chemprop_test_predictions.csv',index=False)
y=test.pIC50;z=test.chemprop_pred_pIC50
metrics={'n':len(test),'rmse':float(np.sqrt(mean_squared_error(y,z))),'mae':float(mean_absolute_error(y,z)),'r2':float(r2_score(y,z)),'pearson':float(pearsonr(y,z).statistic),'spearman':float(spearmanr(y,z).statistic),'best_checkpoint_sha256':hashlib.sha256((p/'chemprop_run/model_0/best.pt').read_bytes()).hexdigest(),'note':'D-MPNN; one seed; early stopping on validation only; exact original split verified'}
(p/'chemprop_metrics.json').write_text(json.dumps(metrics,indent=2),encoding='utf-8');print(json.dumps(metrics,indent=2))
