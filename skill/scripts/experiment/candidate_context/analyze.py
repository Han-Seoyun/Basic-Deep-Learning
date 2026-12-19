"""Matched retrospective comparison and original-screen contrasts. No reselection."""
import csv
import json
import argparse
from io import StringIO
from collections import defaultdict
from pathlib import Path
from statistics import median
from panel import EXP, OUT, KNOWN, rows, panel

LEAD, ALT = 'CHEMBL4931814', 'CHEMBL5952135'
ADC = ['logP','Solubility_AqSolDB','AMES','hERG','DILI']
COLS = ['AttentiveFP','ExtraTrees','CNNscore','CNNaffinity',*ADC]


def render_csv(records):
    f = StringIO()
    w = csv.DictWriter(f,fieldnames=list(records[0]),lineterminator='\n')
    w.writeheader()
    w.writerows(records)
    return f.getvalue()


def contacts():
    data = defaultdict(lambda: defaultdict(list))
    for r in rows('docking_controls/candidate_interactions.csv'):
        data[r['id']][r['protein_residue'],r['interaction']].append(float(r['distance_A']))
    ref = data['B5O_crystal']
    summary, result = {}, []
    for k,items in data.items():
        pos = {x[0] for x in items}
        base = {x[0] for x in ref}
        summary[k] = dict(unique_residues=len(pos),shared_residues=sorted(pos & base),
                          residue_jaccard=round(len(pos & base)/len(pos | base),4),
                          typed_shared=len(items.keys() & ref.keys()),typed_union=len(items.keys() | ref.keys()),
                          typed_jaccard=round(len(items.keys() & ref.keys())/len(items.keys() | ref.keys()),4),
                          atom_pairs=sum(map(len,items.values())))
        for (res,typ),distances in sorted(items.items()):
            result.append(dict(id=k,residue=res,type=typ,atom_pairs=len(distances),
                min_distance_A=round(min(distances),5),same_residue=res in base,
                same_residue_type=(res,typ) in ref))
    return summary,result


def analyze():
    from rdkit import Chem, DataStructs
    from rdkit.Chem import rdFingerprintGenerator
    samples = panel()
    assert samples == {r['id']:r['smiles'] for r in rows('candidate_context/panel.csv')}
    g = rdFingerprintGenerator.GetMorganGenerator(radius=2,fpSize=2048)
    fp = {i:g.GetFingerprint(Chem.MolFromSmiles(s)) for i,s in samples.items()}
    def indexed(path):
        data = rows(path)
        mapped = {r['id']:r for r in data}
        assert len(mapped) == len(data)
        return mapped
    a = indexed('candidate_context/activity.csv')
    b = indexed('candidate_context/admet.csv')
    original = {**indexed('robustness/candidates.csv'),**indexed('analogue_evaluation/exploratory_subset.csv')}
    assert a.keys()==b.keys()==samples.keys()
    poses = defaultdict(list)
    with (OUT/'poses.sdf').open('rb') as f:
        for m in Chem.ForwardSDMolSupplier(f,sanitize=False,removeHs=False):
            poses[m.GetProp('_Name')].append(tuple(float(m.GetProp(k)) for k in COLS[2:4]))
    assert poses.keys()==samples.keys() and all(len(v)==3 for v in poses.values())
    observations = rows('training/DHODH_accepted_measurements.csv')
    all_rows, refs, delta = [], {}, []
    keys = ['gnn_pIC50_mean','ecfp_extratrees_pIC50','best_CNNscore','best_CNNaffinity',*ADC[1:]]
    for i,s in samples.items():
        assert b[i]['smiles']==s and b[i]['status']=='ok'
        values = [float(a[i][k]) for k in COLS[:2]] + list(max(poses[i],key=lambda pair:pair[0])) + [float(b[i][k]) for k in ADC]
        v = dict(zip(COLS,values,strict=True))
        if i in KNOWN:
            obs = [float(r['pIC50']) for r in observations if r['chembl_id']==i]
            assert max(obs)-min(obs)>1 and not any(r['chembl_id']==i for r in rows('training/DHODH_curated.csv'))
            refs[i] = dict(name=KNOWN[i],n=len(obs),min=round(min(obs),4),median=round(median(obs),4),max=round(max(obs),4))
        else:
            old = original[i]
            for k,field in zip(COLS[:2]+ADC[1:],keys[:2]+keys[4:],strict=True):
                if abs(float(old[field])-v[k])>1e-4:
                    raise ValueError((i,k,old[field],v[k]))
            if i.startswith('M2M'):
                change={k:round(float(old[k])-float(original[LEAD][k]),5) for k in keys}
                delta.append(dict(id=i,scaffold=old['scaffold_id'],unspecified=old['unspecified_stereo'],**change))
        all_rows.append(dict(id=i,name=KNOWN.get(i,i),tanimoto_to_lead=round(DataStructs.TanimotoSimilarity(fp[i],fp[LEAD]),5),
                             **{k:round(v[k],5) for k in COLS}))
    interactions,details = contacts()
    objectives = dict(zip([keys[0],*keys[3:]],[1,1,1,-1,-1,-1],strict=True))
    for row in delta:
        row['strictly_better'] = sum(row[k]*sign>0 for k,sign in objectives.items())
    counts = {k:sum(r[k]*sign>0 for r in delta) for k,sign in objectives.items()}
    assert len(delta)==7
    assert {r['id'] for r in details if r['same_residue_type']} >= {LEAD+'_s1','B5O_crystal'}
    assert {(r['residue'],r['type']) for r in details if r['id']==LEAD+'_s1'} == {
        ('ALA59.A','VdWContact'),('LEU359.A','Hydrophobic')}
    assert interactions[LEAD+'_s1']['typed_shared']==1 and interactions[LEAD+'_s1']['shared_residues']==['ALA59.A','LEU359.A']
    summary = dict(
        scope='사후 동일조건 비교. 11개 각각 입력 SMILES 하나를 ETKDGv3로 1회 준비, 미지정은 임의 3D 배치. GNINA seed 20261216, 6J3B, 3 poses 중 최대 CNNscore와 그 pose의 CNNaffinity. 다중 상태 최초/후속 선별값과 혼용하거나 재선정하지 않는다.',
        methods='학습된 AttentiveFP 3 seed 평균·ExtraTrees pIC50, ADMET-AI 2.0.1 예측 및 logP, 비키랄 Morgan r2 2048 Tanimoto 대 최초 후보. AMES/hERG/DILI는 낮을수록 유리한 모델 점수.',
        new_panel=all_rows,reference_observations=refs,
        observations_scope='ChEMBL 사람 DHODH IC50 관측의 pIC50 기술통계. 두 대조 모두 범위가 1 초과해 원래 정제 학습집합 제외. assay 간 차이가 있어 후보 예측과 관측의 직접 우열 판정 금지.',
        original_panel=[dict(id=i,**{k:float(r[field]) for k,field in zip(
            COLS[:4]+ADC[1:],keys,strict=True)},nearest_train_tanimoto=float(r['nearest_train_tanimoto']))
                        for i,r in original.items()],
        original_contrasts=delta,original_better_counts=counts,
        contrast_scope='원래 후속 7개와 최초 후보 간 차이(유사체−후보). 기존 다중 상태 대표값 기준. strictly_better는 기존 6개 목적 중 엄격히 더 나은 수이며 순위나 가중 점수가 아니다. 미지정 구조와 입체이성질체는 독립 골격으로 세지 않는다.',
        original_ProLIF=interactions,contact_scope='기존 6J3B B5O 결정 및 원래 대표 docking pose의 잔기, (잔기,유형) 집합 교집합/합집합. ALA59 VdWContact 일치. LEU359는 B5O VdWContact, 최초 후보 Hydrophobic. 보조인자 제외. 접촉 유사도와 원자쌍 수는 친화도 지표가 아니다.')
    return {'comparison.csv':render_csv(all_rows),'contacts.csv':render_csv(details),
            'analogue_deltas.csv':render_csv(delta),'summary.json':json.dumps(summary,ensure_ascii=False,indent=2,allow_nan=False)+'\n'}


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--admet',type=Path)
    ap.add_argument('--check',action='store_true')
    args=ap.parse_args()
    if args.admet and not args.check:
        with args.admet.open(encoding='utf-8-sig',newline='') as f:
            data=[{k:r[k] for k in ['id','smiles','status',*ADC]} for r in csv.DictReader(f)]
        (OUT/'admet.csv').write_text(render_csv(data),encoding='utf8',newline='')
    for name,content in analyze().items():
        if args.check:
            if (OUT/name).read_text('utf8')!=content:
                raise ValueError(name)
        else:
            (OUT/name).write_text(content,encoding='utf8',newline='')
    print('11 structures, 33 poses, 7 original contrasts and ProLIF contact sets verified.')

