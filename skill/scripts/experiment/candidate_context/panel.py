"""Prepare a matched panel, then score with the frozen DHODH ensemble in its environment."""
from pathlib import Path
import csv
import sys
import json

ROOT = Path(__file__).resolve().parents[4]
EXP = ROOT / 'experiment'
OUT = EXP / 'candidate_context'
KNOWN = {'CHEMBL38434': 'brequinar', 'CHEMBL973': 'teriflunomide'}


def rows(name):
    with (EXP / name).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def panel():
    samples = {}
    for r in rows('training/DHODH_accepted_measurements.csv'):
        i = r['chembl_id']
        if i in KNOWN:
            assert samples.setdefault(i,r['canonical_smiles']) == r['canonical_smiles']
    for r in rows('robustness/candidates.csv'):
        samples[r['id']] = r['canonical_smiles']
    for r in rows('analogue_evaluation/exploratory_subset.csv'):
        samples[r['id']] = r['smiles']
    assert len(samples) == 11 and set(KNOWN) <= samples.keys()
    return dict(sorted(samples.items()))


def prepare():
    from rdkit import Chem
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'docking_controls'))
    from run import embed
    OUT.mkdir(exist_ok=True)
    samples = panel()
    with (OUT/'panel.csv').open('w',encoding='utf8',newline='') as file:
        writer = csv.writer(file)
        writer.writerow(['id','smiles'])
        writer.writerows(samples.items())
    with (OUT/'input.sdf').open('w',encoding='utf8') as f:
        for i,s in samples.items():
            mol = embed(s,i)
            if mol is None:
                raise ValueError(i)
            f.write(Chem.MolToMolBlock(mol)+'$$$$\n')


def activity():
    import numpy as np
    import torch
    import joblib
    from rdkit import Chem
    from rdkit.Chem import rdFingerprintGenerator
    sys.path.insert(0,str(ROOT/'skill/scripts/deep'))
    from train_gnn import model, graph, predict
    cfg = json.loads((EXP/'models/gnn_config.json').read_bytes())
    samples = panel()
    graphs = [graph(s) for s in samples.values()]
    preds = []
    for seed in cfg['seeds']:
        network = model()
        network.load_state_dict(torch.load(EXP / f'models/attentivefp_seed{seed}.pt',
                                           map_location='cpu', weights_only=True))
        preds.append(predict(network,graphs)*cfg['label_sd_train'] + cfg['label_mean_train'])
    gen = rdFingerprintGenerator.GetMorganGenerator(radius=2,fpSize=2048)
    X = np.stack([gen.GetFingerprintAsNumPy(Chem.MolFromSmiles(s)) for s in samples.values()])
    et = joblib.load(EXP/'models/ecfp_extratrees.joblib').predict(X)
    with (OUT/'activity.csv').open('w',newline='') as f:
        w = csv.writer(f)
        w.writerow(['id','AttentiveFP','ExtraTrees'])
        w.writerows(zip(samples,np.mean(preds,axis=0),et,strict=True))


if __name__ == '__main__':
    {'prepare':prepare,'activity':activity}[sys.argv[1]]()
