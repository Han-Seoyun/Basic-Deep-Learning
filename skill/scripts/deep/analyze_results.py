"""Derive auditable shortlist and publication-ready figures; no report prose."""
import json,hashlib,time
from pathlib import Path
import numpy as np,pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from rdkit import Chem,DataStructs,RDLogger
from rdkit.Chem import Draw,rdFingerprintGenerator,AllChem
from sklearn.decomposition import PCA
ROOT=Path.cwd().resolve()/'experiment';F=ROOT/'figures';RDLogger.DisableLog('rdApp.*')
plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'figure.dpi':140,'savefig.dpi':220})
colors={'ChEMBL37':'#267DAD','REINVENT':'#E08A35'}
def save(name):plt.savefig(F/name,bbox_inches='tight');plt.close()
def js(name,data):(ROOT/name).write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False))
def main():
 chem=pd.read_csv(ROOT/'screening/chembl_gnn_predictions.csv');gen=pd.read_csv(ROOT/'screening/generated_gnn_predictions.csv');frames=[chem,gen]
 counts=[];choices=[];used=set();fpgen=rdFingerprintGenerator.GetMorganGenerator(radius=2,fpSize=2048)
 plans=[(chem[chem.nearest_train_tanimoto>=.4],'ChEMBL37',60,'nearer_training_chemistry'),(chem[chem.nearest_train_tanimoto<.4],'ChEMBL37',20,'exploration'),(gen,'REINVENT',20,'generated_exploration')]
 for df,name,quota,track in plans:
  pool=df[~df.known_dhodh_any_activity].copy()
  if name=='REINVENT':pool=pool[pool.absent_from_chembl37_valid_canonical]
  pool=pool.sort_values(['ranking_score','chembl_id'],ascending=[False,True]);selected=[]
  for _,r in pool.iterrows():
   if r.scaffold in used:continue
   r=r.copy();r['selection_track']=track;selected.append(r);used.add(r.scaffold)
   if len(selected)>=quota:break
  choices.extend(selected);counts.append({'source':name,'track':track,'scored':len(df),'unknown_target_pool':len(pool),'selected_for_docking':len(selected),'quota':quota})
 shortlist=pd.DataFrame(choices);shortlist['domain_flag']=np.where(shortlist.nearest_train_tanimoto>=.4,'nearer_training_chemistry','extrapolative');shortlist['track_order']=shortlist.selection_track.map({'nearer_training_chemistry':0,'exploration':1,'generated_exploration':2});shortlist=shortlist.sort_values(['track_order','ranking_score','chembl_id'],ascending=[True,False,True]);shortlist['stage']='pre_docking_priority_only';shortlist['phosphorus_acid_motifs']=[len(Chem.MolFromSmiles(x).GetSubstructMatches(Chem.MolFromSmarts('P(=O)(O)O'))) for x in shortlist.canonical_smiles];shortlist.to_csv(ROOT/'screening/docking_priority_100.csv',index=False)
 cols=['chembl_id','source','canonical_smiles','scaffold','gnn_pIC50_mean','gnn_seed_sd','ranking_score','ecfp_extratrees_pIC50','nearest_train_tanimoto','domain_flag','AMES','hERG','DILI','Solubility_AqSolDB','QED']
 shortlist.head(10)[cols].to_csv(ROOT/'screening/preliminary_top10.csv',index=False)
 # Fixed criteria, no experimental labels are used for ranking new candidates.
 js('screening/selection_summary.json',{'status':'pre_docking_only_not_final_drug_candidates','per_source':counts,'rules':['ADMET filters in filter_config.json','Uniform priority sample of 30,000 ADMET-passing ChEMBL rows','Remove duplicate structures and multifragment structures','Exclude any molecule in downloaded DHODH activity records, regardless of label or split','Rank by AttentiveFP mean minus seed SD, one compound per Murcko scaffold','After an initial rank-only audit yielded 99/100 low-similarity candidates, select 60 ChEMBL with nearest-train Tanimoto >=0.4, 20 lower-similarity ChEMBL, and 20 generated exploration structures; 0.4 is a heuristic, not a validated applicability domain','Generated structures must be absent from full successful ChEMBL37 canonical list'],'selected_unique_scaffolds':shortlist.scaffold.nunique(),'domain_flag_counts':shortlist.domain_flag.value_counts().to_dict(),'limits':['No GNINA predictions yet','Seed SD is disagreement, not calibrated predictive uncertainty','Biochemical IC50 does not imply AML cellular differentiation','Single assay-pooled target model cannot establish kinase/other-target selectivity','Top neighborhood candidates include phosphorus-acid motifs: physiological ionization and intracellular access are unmodeled; ADMET pass is not proof of usable cellular exposure']})
 # Structural diversity using a documented sample of random pairs.
 diversity=[];rng=np.random.default_rng(20261116)
 for label,df in [('ChEMBL_screened',chem),('Generated_ADMET_pass',gen),('Docking_priority',shortlist)]:
  mols=[Chem.MolFromSmiles(s) for s in df.canonical_smiles];fps=[fpgen.GetFingerprint(m) for m in mols];n=len(fps);pairs=rng.integers(0,n,(10000,2));pairs=pairs[pairs[:,0]!=pairs[:,1]];sims=[DataStructs.TanimotoSimilarity(fps[i],fps[j]) for i,j in pairs]
  vc=df.scaffold.value_counts();prob=vc/len(df)
  diversity.append({'set':label,'unique_structures':df.canonical_smiles.nunique(),'unique_scaffolds':df.scaffold.nunique(),'scaffold_fraction':df.scaffold.nunique()/len(df),'scaffold_entropy_nats':float(-(prob*np.log(prob)).sum()),'internal_diversity_1_mean_tanimoto':float(1-np.mean(sims)),'sampled_nonself_pairs':len(sims),'median_nearest_train_tanimoto':float(df.nearest_train_tanimoto.median())})
 pd.DataFrame(diversity).to_csv(ROOT/'screening/diversity_metrics.csv',index=False)
 # 1: target feasibility, measured rather than subjective scores.
 cmp=pd.read_csv(ROOT/'target_comparison.csv');fig,axes=plt.subplots(1,2,figsize=(10,3.5));c=['#267DAD' if x=='DHODH' else '#B9C6CF' for x in cmp.target]
 axes[0].barh(cmp.target,cmp.curated_unique_structures,color=c);axes[0].set_xlabel('Curated unique structures');axes[1].barh(cmp.target,cmp.murcko_scaffolds,color=c);axes[1].set_xlabel('Murcko scaffolds');fig.suptitle('Five-target feasibility audit | identical biochemical IC50 curation');save('01_target_comparison.png')
 # 2: funnel and sensitivity.
 f=json.loads((ROOT/'screening/admet_funnel.json').read_text());fig,ax=plt.subplots(1,2,figsize=(11,4));vals=f['counts'];labels=['Input','Prediction OK','Complete endpoints','Physicochemical','No PAINS','Solubility','Toxicity scores'];bars=ax[0].barh(labels,list(vals.values()),color='#267DAD');ax[0].invert_yaxis();ax[0].set_xlim(0,max(vals.values())*1.25);ax[0].ticklabel_format(axis='x',style='sci',scilimits=(6,6));ax[0].set_xlabel('Input rows')
 for bar,n in zip(bars,vals.values()):ax[0].text(n,bar.get_y()+bar.get_height()/2,f' {n:,}',va='center',fontsize=8)
 ax[1].bar(list(f['sensitivity_ames_herg']),list(f['sensitivity_ames_herg'].values()),color='#E08A35');ax[1].set_xlabel('AMES and hERG probability cutoff');ax[1].set_ylabel('Rows retained (DILI < 0.7 fixed)');fig.tight_layout();save('02_screening_funnel.png')
 # 3: held-out evaluation.
 pred=pd.read_csv(ROOT/'training/DHODH_predictions.csv');test=pred[pred.split=='test'];metrics=json.loads((ROOT/'training/metrics.json').read_text());fig,ax=plt.subplots(1,2,figsize=(10,4))
 for axis,col,title in zip(ax,['gnn_mean','ecfp_extratrees'],['AttentiveFP ensemble','ECFP + ExtraTrees']):
  axis.scatter(test.pIC50,test[col],s=15,alpha=.6,color='#267DAD');axis.plot([3,11],[3,11],'--',color='gray');axis.set(xlim=(3,11),ylim=(3,11),xlabel='Observed biochemical pIC50',ylabel='Predicted pIC50',title=title)
 fig.suptitle(f'Scaffold-held-out test | n={len(test)} | no checkpoint selection on test');fig.tight_layout();save('03_heldout_predictions.png')
 # 4: training and endpoint trade-offs.
 lc=pd.read_csv(ROOT/'training/learning_curves.csv');fig,ax=plt.subplots(1,2,figsize=(10,4))
 for seed,g in lc.groupby('seed'):ax[0].plot(g.epoch,g.validation_RMSE,label=str(seed))
 ax[0].set(xlabel='Epoch',ylabel='Validation RMSE (pIC50)',title='Validation trajectories');ax[0].legend(title='Seed')
 for label,g in shortlist.groupby('source'):ax[1].scatter(g.Solubility_AqSolDB,g.gnn_pIC50_mean,s=35,c=colors[label],label=label,alpha=.75)
 ax[1].set(xlabel='Predicted solubility (log mol/L)',ylabel='Predicted pIC50',title='Pre-docking priorities');ax[1].legend();fig.tight_layout();save('04_learning_tradeoff.png')
 # 5: sampled chemical-space projection; axes not measures of novelty.
 train=pd.read_csv(ROOT/'training/DHODH_split.csv');train['source']='DHODH labeled';chemvis=chem.sample(min(4000,len(chem)),random_state=17);genall=pd.read_csv(ROOT/'generated/generated_unique.csv').rename(columns={'smiles':'canonical_smiles'});genall['source']='REINVENT all valid'
 vis=pd.concat([train[['canonical_smiles','source']],chemvis[['canonical_smiles','source']],genall[['canonical_smiles','source']]],ignore_index=True);X=np.stack([fpgen.GetFingerprintAsNumPy(Chem.MolFromSmiles(s)) for s in vis.canonical_smiles]);pca=PCA(n_components=2,svd_solver='randomized',random_state=17);xy=pca.fit_transform(X);vis['PC1']=xy[:,0];vis['PC2']=xy[:,1];vis.to_csv(ROOT/'screening/chemical_space_pca.csv',index=False)
 fig,ax=plt.subplots(figsize=(7,5))
 for label,color in [('ChEMBL37','#A9C6D5'),('REINVENT all valid','#E08A35'),('DHODH labeled','#254558')]:
  d=vis[vis.source==label];ax.scatter(d.PC1,d.PC2,s=8,alpha=.35,label=f'{label} (n={len(d)})',color=color)
 ax.set(xlabel=f'PC1 ({pca.explained_variance_ratio_[0]:.1%})',ylabel=f'PC2 ({pca.explained_variance_ratio_[1]:.1%})',title='Morgan fingerprint PCA | visualization only');ax.legend(fontsize=8);save('05_chemical_space.png')
 js('screening/pca_metadata.json',{'fingerprint':'Morgan radius 2, 2048 bits','random_state':17,'explained_variance_ratio':pca.explained_variance_ratio_.tolist(),'visualization_only':True,'rows':len(vis)})
 # 6: actual preliminary structures.
 top=shortlist.groupby('selection_track',sort=False).head(2);top[cols+['selection_track']].to_csv(ROOT/'screening/structure_panel.csv',index=False);mols=[Chem.MolFromSmiles(s) for s in top.canonical_smiles];legends=[f'{r.chembl_id}\npred pIC50 {r.gnn_pIC50_mean:.2f}; sim {r.nearest_train_tanimoto:.2f}\n{r.source}; pre-docking' for _,r in top.iterrows()]
 opts=Draw.rdMolDraw2D.MolDrawOptions();opts.legendFontSize=22;opts.legendFraction=.2
 Draw.MolsToGridImage(mols,molsPerRow=2,subImgSize=(650,340),legends=legends,drawOptions=opts).save(str(F/'06_preliminary_structures.png'))
 # Docking input geometries: input charge state preserved, no pH claim.
 failures=[];w=Chem.SDWriter(str(ROOT/'structures/docking_priority_100_input_states.sdf'))
 for _,r in shortlist.iterrows():
  m=Chem.AddHs(Chem.MolFromSmiles(r.canonical_smiles));params=AllChem.ETKDGv3();params.randomSeed=20261116
  status=AllChem.EmbedMolecule(m,params)
  if status!=0:failures.append({'id':r.chembl_id,'stage':'embedding'});continue
  ff='none';convergence=None
  if AllChem.MMFFHasAllMoleculeParams(m):convergence=AllChem.MMFFOptimizeMolecule(m,maxIters=500);ff='MMFF'
  m.SetProp('_Name',r.chembl_id);m.SetProp('source',r.source);m.SetProp('preparation','ETKDGv3; original SMILES charge/tautomer preserved; requires pH review');m.SetProp('force_field',ff);m.SetProp('optimization_status',str(convergence));w.write(m)
 w.close();js('structures/ligand_preparation.json',{'requested':len(shortlist),'written':len(shortlist)-len(failures),'failures':failures,'seed':20261116,'pH_adjustment':False,'tautomer_enumeration':False,'status':'input-state geometries; protonation and tautomer review required before docking'})
 print(pd.DataFrame(diversity).to_string(index=False));print('Shortlist',len(shortlist),flush=True)
if __name__=='__main__':main()
