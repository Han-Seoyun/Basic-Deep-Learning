"""Official ADMET-AI inference only; preserves input rows and records failures."""
import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path
import platform
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from rdkit import Chem
from admet_ai import ADMETModel
from admet_ai.constants import DEFAULT_MODELS_DIR, DEFAULT_ADMET_PATH

# Use ADMET-AI resources from the active installation; large duplicate weights
# are kept with the original installation in the parent course directory.


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, default=Path('results'))
    parser.add_argument('--smiles-column', default='smiles')
    args = parser.parse_args()
    source = pd.read_csv(args.input, dtype=str, keep_default_na=False, skip_blank_lines=False, encoding='utf-8-sig')
    if args.smiles_column not in source:
        parser.error(f'Missing column {args.smiles_column!r}. Available: {list(source.columns)}')
    reserved = {'row_id', 'canonical_smiles', 'status', 'error', 'duplicate_of_row_id', 'model'}
    if reserved.intersection(source.columns):
        parser.error(f'Input uses reserved columns: {reserved.intersection(source.columns)}')
    args.output_dir.mkdir(parents=True, exist_ok=True)
    out = source.copy()
    out.insert(0, 'row_id', range(1, len(out) + 1))
    out['canonical_smiles'] = ''
    out['status'] = 'pending'
    out['error'] = ''
    out['duplicate_of_row_id'] = ''
    out['model'] = 'ADMET-AI 2.0.1 official pretrained'
    seen, failures, run_errors = {}, [], []

    def fail(i, stage, kind, message):
        out.at[i, 'status'] = 'failed'
        out.at[i, 'error'] = message
        failures.append({'row_id': i + 1, 'smiles': source.at[i, args.smiles_column],
                         'stage': stage, 'error_type': kind, 'message': message})

    for i, raw in source[args.smiles_column].items():
        s = raw.strip()
        mol = Chem.MolFromSmiles(s) if s else None
        if mol is None or mol.GetNumAtoms() == 0:
            fail(i, 'validation', 'EmptySMILES' if not s else 'InvalidSMILES',
                 'Empty SMILES' if not s else 'RDKit could not parse a nonempty molecule')
            continue
        canonical = Chem.MolToSmiles(mol, isomericSmiles=True)
        out.at[i, 'canonical_smiles'] = canonical
        if canonical in seen:
            out.at[i, 'duplicate_of_row_id'] = str(seen[canonical])
        else:
            seen[canonical] = i + 1

    weights = [{'path': str(p), 'sha256': sha256(p)} for p in sorted(DEFAULT_MODELS_DIR.rglob('*.pt'))]
    cache = {}
    predicted_columns = []
    model = None
    if seen:
        try:
            model = ADMETModel(models_dir=DEFAULT_MODELS_DIR, num_workers=0)
            unique = list(seen)
            # Bounded chunks; a failed chunk is retried molecule by molecule.
            for offset in range(0, len(unique), 256):
                chunk = unique[offset:offset + 256]
                try:
                    result = model.predict(smiles=chunk)
                    if list(result.index) != chunk or not np.isfinite(result.to_numpy()).all():
                        raise ValueError('Prediction alignment or finite-value check failed')
                    predicted_columns = list(result.columns)
                    cache.update({s: result.loc[s].to_dict() for s in chunk})
                except Exception as exc:
                    run_errors.append({'stage': 'batch_prediction', 'error': repr(exc), 'retry': 'individual'})
                    for s in chunk:
                        try:
                            result = model.predict(smiles=[s])
                            if list(result.index) != [s] or not np.isfinite(result.to_numpy()).all():
                                raise ValueError('Prediction alignment or finite-value check failed')
                            predicted_columns = list(result.columns)
                            cache[s] = result.iloc[0].to_dict()
                        except Exception as individual:
                            cache[s] = individual
        except Exception as exc:
            run_errors.append({'stage': 'model_loading', 'error': repr(exc)})
            cache = {s: exc for s in seen}

    if set(predicted_columns).intersection(out.columns):
        raise ValueError('Input columns conflict with prediction endpoint names')
    values = pd.DataFrame(index=out.index, columns=predicted_columns, dtype=float)
    for i in out.index[out.status == 'pending']:
        result = cache[out.at[i, 'canonical_smiles']]
        if isinstance(result, Exception):
            fail(i, 'inference', type(result).__name__, str(result))
        else:
            values.loc[i] = pd.Series(result)
            out.at[i, 'status'] = 'ok'
    out = pd.concat([out, values], axis=1)
    out.to_csv(args.output_dir / 'predictions.csv', index=False, encoding='utf-8-sig')
    pd.DataFrame(failures, columns=['row_id', 'smiles', 'stage', 'error_type', 'message']).to_csv(
        args.output_dir / 'failures.csv', index=False, encoding='utf-8-sig')
    endpoints = pd.read_csv(DEFAULT_ADMET_PATH).set_index('id')
    rows = []
    for col in predicted_columns:
        percentile = '_drugbank_' in col
        base = col.split('_drugbank_')[0] if percentile else col
        info = endpoints.loc[base].to_dict() if base in endpoints.index else {}
        kind = ('percentile' if percentile else 'computed_descriptor' if info.get('category') == 'Physicochemical'
                else 'probability' if info.get('task_type') == 'classification' else 'regression')
        rows.append({'endpoint': col, **info, 'output_kind': kind, 'units': 'percentile (0–100)' if percentile else info.get('units', ''),
                     'output_scale': '0–100; DrugBank relative rank, not safety' if percentile else
                     '0–1; dataset positive-class score' if kind == 'probability' else info.get('units', ''),
                     'positive_class': 'See linked dataset definition; endpoint-dependent' if kind == 'probability' else '',
                     'output_transform': 'Official API output unchanged; no extra sigmoid or unit conversion'})
    pd.DataFrame(rows).to_csv(args.output_dir / 'endpoint_metadata.csv', index=False, encoding='utf-8-sig')
    metadata = {'timestamp_utc': datetime.now(timezone.utc).isoformat(), 'command': sys.argv,
                'input': str(args.input.resolve()), 'input_sha256': sha256(args.input),
                'python': sys.version, 'platform': platform.platform(), 'training_performed': False,
                'official_source': 'https://github.com/swansonk14/admet_ai/tree/v_2.0.1',
                'weights': weights, 'weights_unchanged': all(sha256(w['path']) == w['sha256'] for w in weights),
                'featurizer': 'Unmodified ADMETModel API; Chemprop MoleculeDatapoint / MoleculeDataset defaults',
                'preprocessing': 'RDKit canonical isomeric SMILES; no salt removal or protonation adjustment',
                'device': model.device if model else None, 'rows': len(out),
                'ok': int((out.status == 'ok').sum()), 'failed': len(failures), 'errors_and_retries': run_errors,
                'packages': {d.metadata['Name']: d.version for d in importlib.metadata.distributions()}}
    (args.output_dir / 'run_metadata.json').write_text(json.dumps(metadata, indent=2, ensure_ascii=False))
    print(f"Saved {len(out)} rows: {metadata['ok']} ok, {len(failures)} failed -> {args.output_dir.resolve()}")
    if seen and metadata['ok'] == 0:
        sys.exit(1)


if __name__ == '__main__':
    main()
