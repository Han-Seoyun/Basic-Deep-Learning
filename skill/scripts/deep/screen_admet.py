"""Stream all existing predictions; fixed filters; reproducible bounded subset."""
import pandas as pd,numpy as np,json,time,hashlib
from pathlib import Path
ROOT=Path.cwd().resolve(); OUT=ROOT/'experiment/screening'
SOURCE=ROOT.parent/'admet_ai_inference/full_results/predictions.csv'
cols=['row_id','chembl_id','canonical_smiles','status','molecular_weight','logP','hydrogen_bond_acceptors','hydrogen_bond_donors','tpsa','QED','PAINS_alert','AMES','hERG','DILI','Solubility_AqSolDB','CYP1A2_Veith','CYP2C19_Veith','CYP2C9_Veith','CYP2D6_Veith','CYP3A4_Veith']
config={'seed':20261116,'max_sample_rows':30000,'filters':{'mw':[150,550],'logP':[-1,5],'hba_max':10,'hbd_max':5,'tpsa_max':140,'PAINS_alert':0,'Solubility_AqSolDB_min':-5,'AMES_max_exclusive':0.5,'hERG_max_exclusive':0.5,'DILI_max_exclusive':0.7},'interpretation':'exploratory prioritization; thresholds are heuristic, not clinical safety cutoffs; CYP is annotated, not hard filtered; no target activity used here','sampling':'uniform random priorities seed 20261116 among eligible rows; structure deduplication and scaffold balancing occur downstream'}
(OUT/'filter_config.json').write_text(json.dumps(config,indent=2))
counts=dict.fromkeys(['input','status_ok','complete_required','physchem','no_pains','solubility','toxicity'],0);sens={str(t):0 for t in [.3,.5,.7]};keep=pd.DataFrame();rng=np.random.default_rng(20261116);start=time.time()
hist={k:{'edges':list(np.linspace(lo,hi,41)),'all_ok':[0]*40,'selected':[0]*40} for k,lo,hi in [('molecular_weight',0,1000),('logP',-5,10),('Solubility_AqSolDB',-12,2),('AMES',0,1),('hERG',0,1),('DILI',0,1)]}
for idx,df in enumerate(pd.read_csv(SOURCE,usecols=cols,chunksize=50000)):
 counts['input']+=len(df); d=df[df.status=='ok'].copy();counts['status_ok']+=len(d)
 for k,h in hist.items():h['all_ok']=(np.array(h['all_ok'])+np.histogram(d[k].dropna(),h['edges'])[0]).tolist()
 d=d.dropna(subset=cols[2:]);counts['complete_required']+=len(d)
 d=d[d.molecular_weight.between(150,550)&d.logP.between(-1,5)&(d.hydrogen_bond_acceptors<=10)&(d.hydrogen_bond_donors<=5)&(d.tpsa<=140)];counts['physchem']+=len(d)
 d=d[d.PAINS_alert==0];counts['no_pains']+=len(d)
 d=d[d.Solubility_AqSolDB>=-5];counts['solubility']+=len(d)
 for t in [.3,.5,.7]:sens[str(t)]+=int(((d.AMES<t)&(d.hERG<t)&(d.DILI<.7)).sum())
 d=d[(d.AMES<.5)&(d.hERG<.5)&(d.DILI<.7)].copy();counts['toxicity']+=len(d)
 for k,h in hist.items():h['selected']=(np.array(h['selected'])+np.histogram(d[k],h['edges'])[0]).tolist()
 d['sample_priority']=rng.random(len(d));keep=pd.concat([keep,d]).nsmallest(30000,'sample_priority')
 if idx%5==0:print(counts,flush=True)
keep.sort_values('row_id').to_csv(OUT/'admet_pass_sample_30000.csv',index=False)
(OUT/'admet_funnel.json').write_text(json.dumps({'counts':counts,'sensitivity_ames_herg':sens,'sample_rows':len(keep),'seconds':time.time()-start,'source_bytes':SOURCE.stat().st_size,'full_dataset_unique_structures':'not computed; counts above are input rows'},indent=2))
(OUT/'histograms.json').write_text(json.dumps(hist))
print('DONE',counts,'seconds',time.time()-start,flush=True)
