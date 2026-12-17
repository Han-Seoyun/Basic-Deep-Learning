"""Offline integrity and exact fact-ledger comparison; never a submission approval."""
import argparse
import hashlib
import json
import math
from pathlib import Path


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def pairs_unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f'Duplicate JSON key: {key}')
        out[key] = value
    return out


def load_manifest(path):
    path = Path(path).resolve(strict=True)
    root = path.parent
    def bad_constant(value):
        raise ValueError(f'Non-finite JSON constant: {value}')
    data = json.loads(path.read_text(encoding='utf-8'),
                      object_pairs_hook=pairs_unique, parse_constant=bad_constant)
    if data.get('schema_version') != 1:
        raise ValueError('Unsupported reproduction schema')
    if not isinstance(data.get('files'), list) or not data['files']:
        raise ValueError('Register nonempty files before checking')
    files = {}
    for item in data['files']:
        rel = item['path']
        if not isinstance(rel, str) or not rel or "\\" in rel or Path(rel).is_absolute():
            raise ValueError(f'Expected portable relative path: {rel}')
        file = (root / rel).resolve(strict=True)
        if not file.is_relative_to(root) or not file.is_file():
            raise ValueError(f'File escapes run or is not a file: {rel}')
        if rel in files:
            raise ValueError(f'Duplicate file: {rel}')
        sha = item['sha256']
        if not isinstance(sha, str) or len(sha) != 64 or any(c not in '0123456789abcdef' for c in sha):
            raise ValueError(f'Invalid SHA-256: {rel}')
        if digest(file) != sha:
            raise ValueError(f'File hash mismatch: {rel}')
        files[rel] = sha
    if not isinstance(data.get('facts'), list) or not data['facts']:
        raise ValueError('Register nonempty facts before checking')
    facts = {}
    for fact in data['facts']:
        key = fact['id']
        if not isinstance(key, str) or not key.strip() or key in facts:
            raise ValueError('Missing or duplicate fact ID')
        if 'value' not in fact or not isinstance(fact.get('unit'), str) or not fact['unit'].strip():
            raise ValueError(f'Missing value or unit: {key}')
        # JSON serializability also rejects overflowed numeric literals such as 1e999.
        json.dumps(fact['value'], allow_nan=False)
        refs = fact.get('evidence')
        if not isinstance(refs, list) or not refs or any(not isinstance(x, str) for x in refs):
            raise ValueError(f'Missing evidence references: {key}')
        if len(refs) != len(set(refs)) or any(x not in files for x in refs):
            raise ValueError(f'Unregistered or duplicate evidence reference: {key}')
        facts[key] = {'value': fact['value'], 'unit': fact['unit'],
                      'evidence_hashes': sorted(files[x] for x in refs)}
    return {'path': str(path), 'files': files, 'facts': facts}


def compare(left, right):
    differences = []
    for key in sorted(left['facts'].keys() | right['facts'].keys()):
        if key not in left['facts'] or key not in right['facts']:
            differences.append({'id': key, 'reason': 'fact_set_changed'})
        else:
            for field in ('value', 'unit', 'evidence_hashes'):
                # Distinguish bool, null, number and array values. Dict order is immaterial.
                a = json.dumps(left['facts'][key][field], sort_keys=True, ensure_ascii=False)
                b = json.dumps(right['facts'][key][field], sort_keys=True, ensure_ascii=False)
                if a != b:
                    differences.append({'id': key, 'reason': field + '_changed'})
    return differences


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--compare', type=Path)
    args = parser.parse_args()
    try:
        left = load_manifest(args.manifest)
        differences = compare(left, load_manifest(args.compare)) if args.compare else []
        result = {'status': 'differences_found' if differences else 'integrity_verified_only',
                  'files_checked': len(left['files']), 'facts_checked': len(left['facts']),
                  'differences': differences, 'manual_review_required': True,
                  'not_checked': ['report-to-evidence agreement', 'Solar authorship and session independence',
                                  'conclusion semantics', '11pt and page layout', 'visual readability']}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if differences else 0
    except (ValueError, KeyError, TypeError, OSError) as error:
        print(json.dumps({'status': 'failed', 'error': str(error),
                          'manual_review_required': True}, ensure_ascii=False))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
