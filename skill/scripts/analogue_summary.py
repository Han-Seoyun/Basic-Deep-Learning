"""Reconcile the 262 post-selection analogues without altering the original screening population."""
from pathlib import Path
import argparse
import json
import numpy as np
import pandas as pd
from rdkit import Chem
from rdkit.Chem.Scaffolds import MurckoScaffold
from replay_screen import pareto_analysis

EXP = Path(__file__).resolve().parents[2] / 'experiment'
OUT = EXP / 'analogue_evaluation'
D = OUT / 'docking'
def read(path):
    return json.loads(path.read_bytes())

def inputs():
    x = pd.read_csv(EXP/'generated/seeded/analogues.csv')
    assert len(x)==262 and x.smiles.is_unique and x.first_raw_row.is_unique
    x.insert(0, 'id', x.first_raw_row.map(lambda i:f'M2M_{i:04d}'))
    mols=x.smiles.map(Chem.MolFromSmiles)
    assert mols.map(lambda m: MurckoScaffold.MurckoScaffoldSmiles(mol=m)).eq(x.scaffold).all()
    x['connectivity']=mols.map(lambda m:Chem.MolToSmiles(m,isomericSmiles=False))
    x['unspecified_stereo']=mols.map(lambda m:any(str(c.specified)=='Unspecified' for c in Chem.FindPotentialStereo(m)))
    x['radical']=mols.map(lambda m:any(a.GetNumRadicalElectrons() for a in m.GetAtoms()))
    x['scaffold_id']=x.scaffold.map({s:f'S{i:03d}' for i,s in enumerate(sorted(x.scaffold.unique()),1)})
    assert x.scaffold.nunique()==104 and x.loc[x.radical,'id'].tolist()==['M2M_0106']
    a=pd.read_csv(OUT/'activity/activity.csv')
    old=pd.read_csv(EXP/'expanded_screen/expected/pareto_scenarios.csv')
    control=old[old.id.eq('CHEMBL4931814')].iloc[0]
    for key in ['gnn_pIC50_mean','ecfp_extratrees_pIC50','nearest_train_tanimoto']:
        assert abs(a.loc[a.is_parent,key].item()-control[key])<1e-6
    x['same_connectivity_as_parent']=x.connectivity.eq(Chem.MolToSmiles(Chem.MolFromSmiles(control.canonical_smiles),isomericSmiles=False))
    x['also_in_training_or_holdout']=x.smiles.isin(pd.read_csv(EXP/'training/DHODH_split.csv').canonical_smiles)
    act=['gnn_pIC50_mean','gnn_seed_sd','ecfp_extratrees_pIC50','nearest_train_tanimoto']
    x=x.merge(a.loc[~a.is_parent,['smiles','first_raw_row','compound_id']+act],on=['smiles','first_raw_row'],validate='1:1')
    ad=pd.read_csv(OUT/'admet/predictions.csv')
    assert len(ad)==262 and ad.status.eq('ok').all()
    def weights(path):
        return sorted(w['sha256'] for w in read(path)['weights'])
    w=weights(OUT/'admet/run_metadata.json')
    assert len(w)==10 and w==weights(EXP/'generated/admet/run_metadata.json')
    props='molecular_weight logP hydrogen_bond_acceptors hydrogen_bond_donors tpsa PAINS_alert BRENK_alert NIH_alert Solubility_AqSolDB AMES hERG DILI HIA_Hou PAMPA_NCATS Caco2_Wang CYP3A4_Veith CYP2D6_Veith'.split()
    x=x.merge(ad[['smiles','first_raw_row']+props],on=['smiles','first_raw_row'],validate='1:1')
    assert len(x)==262 and np.isfinite(x[act+props].values).all()
    c=read(EXP/'expanded_screen/inputs/config.json')
    tests={'MW':x.molecular_weight.between(*c['mw']),'logP':x.logP.between(*c['logP']),
           'HBA':x.hydrogen_bond_acceptors.le(c['hba_max']),'HBD':x.hydrogen_bond_donors.le(c['hbd_max']),
           'TPSA':x.tpsa.le(c['tpsa_max']),'logS':x.Solubility_AqSolDB.ge(c['logS_min']),
           'AMES':x.AMES.lt(c['ames_max_exclusive']),'hERG':x.hERG.lt(c['herg_max_exclusive']),
           'DILI':x.DILI.lt(c['dili_max_exclusive'])}
    flags=pd.DataFrame(tests)
    x['admet_pass']=flags.all(axis=1)
    x['admet_failed']=flags.apply(lambda r:'|'.join(r.index[~r]),axis=1)
    x['model_gap']=(x.gnn_pIC50_mean-x.ecfp_extratrees_pIC50).abs()
    x['activity_pass']=(x[['gnn_pIC50_mean','ecfp_extratrees_pIC50']].min(axis=1)>=c['model_min_pIC50']) & x.model_gap.le(c['max_model_gap'])
    x['joint_pass']=x.admet_pass & x.activity_pass
    x['similarity_pass']=x.nearest_train_tanimoto.ge(.4)
    assert not x.smiles.isin(old.canonical_smiles).any()
    return x, (~flags).sum().to_dict()

def aggregate(destination=OUT):
    x,failed=inputs()
    top=pd.read_csv(D/'representatives.csv')
    qc=pd.read_csv(D/'pose_qc.csv')
    assert len(qc)==len(top)==261 and qc.all_22_pass.dtype==bool
    top=top.merge(qc[['id','state_id','all_22_pass','failed_checks']],on=['id','state_id'],validate='1:1')
    top=top.rename(columns={k:'best_'+k for k in ['CNNscore','CNNaffinity','minimizedAffinity','state_id']})
    x=x.merge(top,how='left',on='id',validate='1:1')
    assert x.best_state_id.isna().equals(x.radical)
    x['dock_status']=np.select([x.radical,x.batch.eq(3)],['excluded_Se_radical_no_MMFF','supplement_original_SMILES'],default='standard')
    x['standard_eligible']=x.joint_pass & x.dock_status.eq('standard')
    y,info=pareto_analysis(x[x.standard_eligible].copy())
    x['pareto_6']=x.id.isin(y.loc[y.front_activity_docking_admet,'id'])
    x['exploratory_hit']=x.pareto_6 & x.similarity_pass
    x['hit_and_pose_pass']=x.exploratory_hit & x.all_22_pass.eq(True)
    assert x.loc[x.exploratory_hit,'id'].sort_values().tolist()==info['final_priority_ids']
    scores=pd.read_csv(D/'pose_scores.csv')
    assert len(scores.state_id.unique())==401
    assert np.allclose(top.set_index('id').best_CNNscore.sort_index(),scores[scores.state_valid].groupby('id').CNNscore.max().sort_index())
    x['pose_count']=x.id.map(scores.id.value_counts()).fillna(0).astype(int)
    x['states_docked']=x.id.map(scores.groupby('id').state_id.nunique()).fillna(0).astype(int)
    x['valid_states']=x.id.map(scores[scores.state_valid].groupby('id').state_id.nunique()).fillna(0).astype(int)
    x['dock_available']=x.states_docked.gt(0)
    x['pose_pass']=x.all_22_pass.eq(True)
    x['supplementary']=x.batch.eq(3)
    x=x.sort_values('id')
    x.to_csv(destination/'analogue_results.csv',index=False,encoding='utf-8-sig')
    group=x.groupby(['scaffold_id','scaffold'])
    s=group.agg(n=('id','size'),connectivities=('connectivity','nunique'),members=('id','|'.join))
    cols=['activity_pass','admet_pass','joint_pass','dock_available','supplementary','pose_pass','standard_eligible','pareto_6','exploratory_hit','hit_and_pose_pass']
    for k in cols:
        s[k+'_n']=group[k].sum()
    for k in ['gnn_pIC50_mean','ecfp_extratrees_pIC50','best_CNNscore','best_CNNaffinity','best_minimizedAffinity','Solubility_AqSolDB','AMES','hERG','DILI','nearest_train_tanimoto']:
        s[k+'_median']=group[k].median()
    s['joint_pass_fraction']=s.joint_pass_n/s.n
    s=s.reset_index().sort_values(['n','scaffold_id'],ascending=[False,True])
    assert len(s)==104 and s.n.sum()==262 and s.dock_available_n.sum()==261
    s.to_csv(destination/'scaffold_summary.csv',index=False,encoding='utf-8-sig')
    x[x.exploratory_hit].to_csv(destination/'exploratory_subset.csv',index=False,encoding='utf-8-sig')
    report={'scope':'Separate post-selection Mol2Mol calculation. The historical 2507-parent screen is unchanged. All scores are computational predictions.',
            'unique_smiles':len(x),'distinct_nonisomeric_smiles':x.connectivity.nunique(),'scaffolds':len(s),
            'singleton_scaffolds':int(s.n.eq(1).sum()),'same_connectivity_as_parent':int(x.same_connectivity_as_parent.sum()),
            'unassigned_stereo':int(x.unspecified_stereo.sum()),'in_training_or_holdout':int(x.also_in_training_or_holdout.sum()),
            'predictions':{'activity':len(x),'ADMET':len(x)},'counts':{k:{'molecules':int(x[k].sum()),'scaffolds':int((s[k+'_n']>0).sum())} for k in cols},
            'admet_failure_counts_overlapping':failed,'dock_status':x.dock_status.value_counts().to_dict(),
            'valid_states':scores.loc[scores.state_valid,'state_id'].nunique(),'states':scores.state_id.nunique(),'poses':len(scores),'poses_per_state_histogram':scores.state_id.value_counts().value_counts().to_dict(),
            'exceptions':x.loc[x.dock_status.ne('standard'),['id','dock_status']].to_dict('records'),
            'scaffold_method':'Group member measurements by nonchiral Murcko scaffold. Medians omit missing docking values. Scaffolds were not docked as molecules.',
            'pareto_scope':'Only standard-docked analogues passing both activity and ADMET. PoseBusters is a diagnostic, not a filter.',
            'pareto':info,'joint_and_similarity':int((x.joint_pass & x.similarity_pass).sum()),
            'similarity_sensitivity':{str(v):int((x.pareto_6 & x.nearest_train_tanimoto.ge(v)).sum()) for v in [.39,.4,.41]},
            'pareto_and_similarity_nonisomeric_smiles':x.loc[x.exploratory_hit,'connectivity'].nunique()}
    (destination/'summary.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf8')
    return report

def verify():
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        dest=Path(tmp)
        report=aggregate(dest)
        for name in ['analogue_results.csv','scaffold_summary.csv','exploratory_subset.csv']:
            pd.testing.assert_frame_equal(pd.read_csv(dest/name),pd.read_csv(OUT/name),rtol=1e-9,atol=1e-10)
        assert read(dest/'summary.json')==read(OUT/'summary.json')
    raw=pd.read_csv(D/'pose_scores.csv')
    qc=pd.read_csv(D/'pose_qc.csv')
    checks=qc.loc[:,'mol_pred_loaded':'volume_overlap_with_waters']
    assert checks.shape==(261,22) and checks.dtypes.eq(bool).all()
    assert checks.all(axis=1).equals(qc.all_22_pass)
    assert not raw.duplicated(['state_id','pose']).any()
    expected=pd.concat([pd.read_csv(D/n) for n in ['verified_states.csv','supplementary_states.csv']])
    assert set(zip(raw.id,raw.state_id))==set(zip(expected.id,expected.state_id))
    assert raw.groupby('state_id').size().between(1,9).all()
    assert raw[raw.state_valid].groupby('id').CNNscore.max().round(9).equals(pd.read_csv(D/'representatives.csv').set_index('id').CNNscore.sort_index().round(9))
    print('Verified 262 analogue rows, 104 scaffold groups, 401 states,',len(raw),'poses, 261 representatives and 22 checks each.')
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true')
    if parser.parse_args().check:
        verify()
    else:
        print(json.dumps(aggregate(),ensure_ascii=False))
