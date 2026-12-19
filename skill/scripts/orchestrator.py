#!/usr/bin/env python3
"""Persist and gate a specialist-skill report run; never edits experiment inputs."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path.cwd().resolve()
RUNS = ROOT / 'report' / 'orchestration'
REQUIRED_FINAL_ROLES = {'admet_summary', 'target', 'docking', 'selection', 'candidates', 'figure'}
STAGES = {
    'evidence-audit': ('01_evidence_audit.json', 'screening-evidence-audit'),
    'target-model': ('02_target_model.json', 'screening-target-model-analysis'),
    'diversity': ('03_molecular_diversity.json', 'screening-molecular-diversity'),
    'visuals': ('04_visual_selection.json', 'screening-figure-curation'),
    'report': ('05_report_handoff.json', 'screening-report-author-qa'),
}
PAYLOAD_FIELDS = {
    'evidence-audit': {'gate_final_report', 'missing_roles', 'hash_mismatches', 'stale_conflicts', 'count_checks'},
    'target-model': {'target_rationale', 'model_roles', 'evaluation', 'selection_flow', 'candidate_readiness', 'claim_evidence'},
    'diversity': {'libraries', 'valid_unique_scaffold_counts', 'novelty_comparisons', 'evaluation_reach', 'claim_limits'},
    'visuals': {'selected_figures', 'selected_tables', 'excluded_duplicates', 'missing_visuals'},
    'report': {'report_status', 'required_questions', 'approved_evidence', 'figure_paths', 'citation_urls', 'section_budget'},
}
ALLOWED_STAGE_STATUS = {
    'evidence-audit': {'pass', 'blocked'},
    'target-model': {'pass', 'blocked'},
    'diversity': {'pass', 'blocked'},
    'visuals': {'pass', 'blocked'},
    'report': {'progress_only', 'ready_for_solar', 'blocked'},
}


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    temporary.replace(path)


def run_dir(run_id):
    path = (RUNS / run_id).resolve()
    if not path.is_relative_to(RUNS.resolve()) or not path.is_dir():
        raise ValueError(f'Unknown or unsafe run id: {run_id}')
    return path


def init():
    manifest = ROOT / 'experiment' / 'manifest.json'
    if not manifest.is_file():
        raise ValueError('Run this command from the project root containing experiment/manifest.json')
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    dest = RUNS / run_id
    suffix = 1
    while dest.exists():
        dest = RUNS / f'{run_id}-{suffix}'
        suffix += 1
    run_id = dest.name
    dest.mkdir(parents=True)
    write(dest / 'state.json', {
        'schema_version': 1, 'run_id': run_id, 'created_at': now(),
        'source_manifest': 'experiment/manifest.json', 'source_manifest_sha256': sha(manifest),
        'status': 'running', 'stages': {key: 'pending' for key in STAGES},
        'report_generation': 'not_started',
    })
    print(run_id)
    return run_id


def audit(run_id):
    dest = run_dir(run_id)
    source_manifest = ROOT / 'experiment' / 'manifest.json'
    manifest_path = dest / 'report_manifest.json' if (dest / 'report_manifest.json').is_file() else source_manifest
    manifest = load(manifest_path)
    state = load(dest / 'state.json')
    if state['source_manifest_sha256'] != sha(source_manifest):
        raise ValueError('Input manifest changed after init; start a new run to preserve provenance')
    role_paths = {}
    mismatches, missing_files, unsafe_paths, duplicate_paths = [], [], [], []
    for item in manifest.get('artifacts', []):
        rel = Path(item['path'])
        path = (ROOT / rel).resolve()
        if not path.is_relative_to(ROOT):
            unsafe_paths.append(item['path'])
            continue
        if not path.is_file():
            missing_files.append(item['path'])
            continue
        actual = sha(path)
        if actual != item.get('sha256'):
            mismatches.append({'path': item['path'], 'expected': item.get('sha256'), 'actual': actual})
        if item['path'] in role_paths:
            duplicate_paths.append(item['path'])
        role_paths.setdefault(item['path'], set()).add(item.get('role'))
    roles = {item.get('role') for item in manifest.get('artifacts', [])}
    missing_roles = sorted(REQUIRED_FINAL_ROLES - roles)
    stale_conflicts = []
    summary_path = next(ROOT / item['path'] for item in manifest['artifacts'] if item['role'] == 'analysis_summary')
    docking_validation = ROOT / 'experiment' / 'gnina_screen' / 'final_validation.json'
    if summary_path.is_file() and docking_validation.is_file():
        summary = load(summary_path)
        validation = load(docking_validation)
        if 'pre-docking' in str(summary.get('status', '')).lower() or 'GNINA candidate docking' in summary.get('remaining', []):
            if validation.get('all_states_present'):
                stale_conflicts.append({
                    'summary': 'experiment/results_summary.json',
                    'newer_evidence': 'experiment/gnina_screen/final_validation.json',
                    'detail': '요약은 도킹 전 상태지만 GNINA 상태별 실행 검증 파일이 존재한다.',
                })
    verification_path = next(ROOT / item['path'] for item in manifest['artifacts'] if item['role'] == 'verification')
    if verification_path.is_file() and docking_validation.is_file():
        verification = load(verification_path)
        limits = ' '.join(map(str, verification.get('limits', []))).lower()
        if 'gnina docking and protonation checks not performed' in limits and load(docking_validation).get('all_states_present'):
            stale_conflicts.append({
                'summary': 'experiment/verification.json',
                'newer_evidence': 'experiment/gnina_screen/final_validation.json',
                'detail': '검증 요약의 미실행 문구가 후속 GNINA 산출물과 충돌한다.',
            })
    count_checks = []
    def check_count(label, observed, expected):
        passed = observed is not None and expected is not None and observed == expected
        count_checks.append({'check': label, 'observed': observed, 'expected': expected, 'passed': passed})
    def maybe_json(rel):
        path = ROOT / rel
        return load(path) if path.is_file() else None
    validation = maybe_json('experiment/admet/validation_report.json')
    summary = load(summary_path)
    if validation and summary:
        funnel = summary.get('admet_funnel', {}).get('counts', {})
        check_count('ADMET input rows vs saved verification', funnel.get('input'), validation.get('expected_rows'))
        check_count('ADMET successful rows vs saved verification', funnel.get('status_ok'), validation.get('ok'))
        check_count('ADMET output row accounting', validation.get('ok', 0) + validation.get('failed', 0),
                    validation.get('input_output_rows'))
    generated = maybe_json('experiment/generated/diversity_summary.json')
    if generated and summary:
        for field, summary_field in [('returned_rows', 'returned_rows'), ('rdkit_valid_rows', 'rdkit_valid_rows'),
                                     ('unique_valid_structures', 'unique_valid_structures'),
                                     ('murcko_scaffolds', 'murcko_scaffolds')]:
            check_count(f'REINVENT {field} vs project summary', generated.get(field),
                        summary.get('generation', {}).get(summary_field))
    metrics = maybe_json('experiment/training/metrics.json')
    if metrics:
        check_count('Held-out model test n agreement', metrics['ensemble']['test'].get('n'),
                    metrics['ECFP_ExtraTrees']['test'].get('n'))
    gnina_small = maybe_json('experiment/gnina_screen/summary.json')
    if gnina_small:
        check_count('GNINA priority input/output ID coverage', gnina_small.get('valid_input_records'),
                    gnina_small.get('output_unique_ids'))
        check_count('GNINA priority pose count', gnina_small.get('input_records', 0) * 9,
                    gnina_small.get('output_poses'))
        check_count('GNINA priority missing IDs', len(gnina_small.get('missing_ids', [])), 0)
    gnina_full = maybe_json('experiment/gnina_screen/final_validation.json')
    if gnina_full:
        check_count('GNINA expanded state coverage', gnina_full.get('unique_input_state_ids'),
                    gnina_full.get('unique_output_state_ids'))
        check_count('GNINA expanded parent coverage', gnina_full.get('parents_expected'),
                    gnina_full.get('parents_with_output'))
        check_count('GNINA expanded missing states', len(gnina_full.get('missing_state_ids', [])), 0)
    count_failures = [item for item in count_checks if not item['passed']]
    blockers = []
    chart_sources = manifest.get('chart_sources', [])
    for item in chart_sources:
        source = (ROOT / item['path']).resolve()
        if not source.is_relative_to(ROOT) or not source.is_file() or sha(source) != item['sha256']:
            blockers.append({'type': 'chart_source_changed', 'items': [item['path']]})
    for label, values in [('unsafe_paths', unsafe_paths), ('missing_files', missing_files),
                          ('hash_mismatches', mismatches), ('duplicate_paths', duplicate_paths),
                          ('missing_roles', missing_roles), ('stale_conflicts', stale_conflicts)]:
        if values:
            blockers.append({'type': label, 'items': values})
    if count_failures:
        blockers.append({'type': 'count_mismatches', 'items': count_failures})
    result = {
        'schema_version': 1, 'skill': STAGES['evidence-audit'][1], 'status': 'blocked' if blockers else 'pass',
        'created_at': now(), 'run_id': run_id, 'manifest_hash': sha(manifest_path),
        'gate_final_report': not blockers, 'roles_present': sorted(x for x in roles if x),
        'missing_roles': missing_roles, 'hash_mismatches': mismatches, 'missing_files': missing_files,
        'unsafe_paths': unsafe_paths, 'duplicate_paths': duplicate_paths,
        'stale_conflicts': stale_conflicts, 'count_checks': count_checks, 'findings': [],
        'limitations': ['해시·파일 확인만으로 과학적 타당성을 인증하지 않는다.'], 'blockers': blockers,
        'inputs': [{'path': 'experiment/manifest.json', 'sha256': sha(source_manifest)}],
    }
    if manifest_path != source_manifest:
        result['inputs'].append({'path': manifest_path.relative_to(ROOT).as_posix(), 'sha256': sha(manifest_path)})
    inspected_paths = {item['path'] for item in result['inputs']}
    inspected_paths.update(item['path'] for item in chart_sources)
    inspected_paths.update(item['path'] for item in manifest.get('artifacts', []))
    inspected_paths.update([
        'experiment/admet/validation_report.json', 'experiment/results_summary.json',
        'experiment/verification.json', 'experiment/generated/diversity_summary.json',
        'experiment/training/metrics.json', 'experiment/gnina_screen/summary.json',
        'experiment/gnina_screen/final_validation.json',
    ])
    result['inputs'] = [
        {'path': relative, 'sha256': sha((ROOT / relative).resolve())}
        for relative in sorted(inspected_paths)
        if (ROOT / relative).resolve().is_relative_to(ROOT) and (ROOT / relative).is_file()
    ]
    write(dest / '01_evidence_audit.json', result)
    state['stages']['evidence-audit'] = result['status']
    state['status'] = 'blocked' if blockers else (
        'ready_for_solar' if state['stages'].get('report') == 'ready_for_solar' else 'running')
    write(dest / 'state.json', state)
    print(json.dumps({'run_id': run_id, 'status': result['status'], 'gate_final_report': result['gate_final_report'],
                      'missing_roles': missing_roles, 'stale_conflicts': len(stale_conflicts),
                      'hash_mismatches': len(mismatches)}, ensure_ascii=False))


def verify_argument_review(handoff, qa):
    """Validate an archived question review for historical records only."""
    if handoff['section_budget'].get('writing_mode') != 'research_article':
        return  # Older review records retain their original contract.
    checks = qa.get('argument_checks', {})
    questions = handoff['required_questions']
    if not isinstance(checks, dict) or set(checks) != set(questions):
        raise ValueError('Review all four research questions in argument_checks')
    for key, question in questions.items():
        item = checks[key]
        if (not isinstance(item, dict) or item.get('passed') is not True
                or item.get('page') not in qa['reviewed_pages']
                or item.get('evidence') not in question['evidence']
                or not isinstance(item.get('detail'), str) or not item['detail'].strip()):
            raise ValueError(f'Missing body location, evidence or reasoning review for {key}')


def record(run_id, stage, status):
    if status not in ALLOWED_STAGE_STATUS[stage]:
        raise ValueError(f'Invalid status for {stage}: {status}')
    dest = run_dir(run_id)
    state_path = dest / 'state.json'
    state = load(state_path)
    filename, skill_name = STAGES[stage]
    output = dest / filename
    if not output.is_file():
        raise ValueError(f'Write the contracted output first: {filename}')
    payload = load(output)
    if payload.get('skill') != skill_name:
        raise ValueError(f'{filename} has the wrong skill identifier')
    common_fields = {'schema_version', 'skill', 'status', 'created_at', 'run_id', 'inputs', 'findings', 'limitations', 'blockers'}
    required = common_fields | PAYLOAD_FIELDS[stage]
    missing = sorted(required - payload.keys())
    if missing:
        raise ValueError(f'{filename} is missing contract fields: {missing}')
    if payload['schema_version'] != 1 or not isinstance(payload['inputs'], list):
        raise ValueError(f'{filename} has an unsupported schema or inputs type')
    if payload['run_id'] != run_id:
        raise ValueError(f'{filename} belongs to a different harness run')
    for item in payload['inputs']:
        source = (ROOT / item['path']).resolve()
        if not source.is_relative_to(ROOT) or not source.is_file() or sha(source) != item.get('sha256'):
            raise ValueError(f"Stale or unsafe specialist input: {item['path']}")
    if status in {'pass', 'ready_for_solar'} and payload['blockers']:
        raise ValueError('A passing stage cannot contain unresolved blockers')
    if not all(isinstance(payload[field], list) for field in ['findings', 'limitations', 'blockers']):
        raise ValueError(f'{filename} findings, limitations, blockers must be arrays')
    actual_status = payload.get('report_status') if stage == 'report' else payload.get('status')
    if actual_status != status:
        raise ValueError(f'{filename} status must match --status {status}')
    if stage != 'evidence-audit' and stage != 'report':
        audit_path = dest / '01_evidence_audit.json'
        if not audit_path.is_file():
            raise ValueError('Run the evidence audit before domain analysis')
    if stage == 'report':
        for prerequisite in ['01_evidence_audit.json', '02_target_model.json',
                             '03_molecular_diversity.json', '04_visual_selection.json']:
            if not (dest / prerequisite).is_file():
                raise ValueError(f'Missing prerequisite handoff: {prerequisite}')
        if status == 'ready_for_solar':
            if load(dest / '01_evidence_audit.json').get('gate_final_report') is not True:
                raise ValueError('Evidence audit blocks final Solar generation')
            manifest_path = dest / 'report_manifest.json'
            audit_data = load(dest / '01_evidence_audit.json')
            audited_manifest = next((item for item in audit_data.get('inputs', [])
                                     if item.get('path') == manifest_path.relative_to(ROOT).as_posix()), None)
            if not manifest_path.is_file() or not audited_manifest or audited_manifest.get('sha256') != sha(manifest_path):
                raise ValueError('The run-specific report manifest has not passed the latest audit')
            if load(manifest_path).get('source_manifest_sha256') != state.get('source_manifest_sha256'):
                raise ValueError('Run-specific manifest provenance differs from this run')
            questions = payload['required_questions']
            required_questions = {'target_rationale', 'model_selection', 'candidate_structure', 'expanded_search'}
            if set(questions) != required_questions or any(
                    not questions[key].get('answered') or not questions[key].get('evidence')
                    for key in required_questions):
                raise ValueError('All four assignment questions need evidence-backed answers')
            if payload['section_budget'].get('writing_mode') == 'research_article':
                approved = {item['path'] for item in payload['approved_evidence']}
                if any(set(q['evidence']) - approved for q in questions.values()):
                    raise ValueError('Required research question evidence missing from approved inputs')
            if payload['section_budget'].get('max_pages') != 20:
                raise ValueError('Report must preserve the assignment maximum of 20 pages')
            for prerequisite in ['02_target_model.json', '03_molecular_diversity.json', '04_visual_selection.json']:
                if load(dest / prerequisite).get('status') != 'pass':
                    raise ValueError(f'Prerequisite did not pass: {prerequisite}')
    state['stages'][stage] = status
    if status in {'blocked', 'progress_only'}:
        state['status'] = status
    elif all(x in {'pass', 'ready_for_solar'} for x in state['stages'].values()):
        state['status'] = 'ready_for_solar'
    if stage == 'report':
        state['report_generation'] = 'ready_for_solar' if status == 'ready_for_solar' else status
    write(state_path, state)
    print(f'{stage}: {status}')


def package(run_id):
    dest = run_dir(run_id)
    for stage in ['target-model', 'diversity', 'visuals']:
        record(run_id, stage, 'pass')
    for fname in ['02_target_model.json', '03_molecular_diversity.json', '04_visual_selection.json']:
        if load(dest / fname).get('status') != 'pass':
            raise ValueError(f'Specialist output did not pass: {fname}')
    candidate = load(dest / '02_target_model.json').get('candidate_readiness', {})
    if candidate.get('status') != 'selected' or not candidate.get('evidence'):
        raise ValueError('Final candidates lack a selected status or evidence references')
    manifest_path = ROOT / 'experiment' / 'manifest.json'
    if sha(manifest_path) != load(dest / 'state.json')['source_manifest_sha256']:
        raise ValueError('Source manifest changed during this run')
    manifest = load(manifest_path)
    visuals = load(dest / '04_visual_selection.json')
    selected_visuals = visuals.get('selected_figures', [])
    if not selected_visuals:
        raise ValueError('At least one evidence-backed figure must be selected for the report')
    selected_figure_paths = {item['path'] for item in selected_visuals}
    artifacts = [a for a in manifest['artifacts']
                 if a.get('role') != 'figure' or a.get('path') in selected_figure_paths]
    def add(path, role, description):
        source = (ROOT / path).resolve()
        if not source.is_file() or not source.is_relative_to(ROOT):
            raise ValueError(f'Missing/unsafe report evidence: {path}')
        record = {'path': Path(path).as_posix(), 'role': role, 'sha256': sha(source), 'description': description}
        existing = next((item for item in artifacts if item['path'] == record['path']), None)
        if existing:
            if existing['sha256'] != record['sha256'] or existing['role'] != role:
                raise ValueError(f'Conflicting artifact registration: {path}')
            return existing
        artifacts.append(record)
        return record
    for path, description in [
        ('experiment/gnina_screen/summary.json', 'GNINA priority-100 summary; preliminary and not experimental potency'),
        ('experiment/gnina_screen/final_validation.json', 'State and parent coverage validation for expanded GNINA run'),
        ('skill/references/experiment/gnina_screen/README.md', 'GNINA method, input preparation and limitations'),
    ]:
        add(path, 'docking', description)
    chart_sources = []
    index_path = 'experiment/figures/dhodh/index.json'
    if any(p.startswith('experiment/figures/dhodh/') for p in selected_figure_paths):
        add(index_path, 'chart_data', 'Computed statistics, compound values and chart provenance')
        index = load(ROOT / index_path)
        chart_sources = index['inputs']
        for rel, description in [
            ('raw/chembl_status.json', 'ChEMBL 37 distinct compounds (disinct_compounds), not the number of SMILES input rows.'),
            ('expanded_screen/filters/summary.json', 'Expanded filter criteria. PAINS was NOT an exclusion criterion here.'),
            ('expanded_screen/outputs/replay_summary.json', 'Primary expanded screening and final selection'),
            ('generated/seeded/summary.json', 'Post-selection REINVENT4 Mol2Mol structural exploration'),
            ('generated/seeded/environment.json', 'Seed, software and checkpoint identity'),
            ('analogue_evaluation/summary.json', 'Subsequent activity, ADMET and docking results on the separate Mol2Mol cohort. Supersedes the generation-only status, not the original selection.'),
        ]:
            add('experiment/' + rel, 'analysis', description)
        for item in load(ROOT / 'experiment/reproduction.json')['files']:
            chart_sources.append(item)
        chart_sources.append(dict(path='experiment/reproduction.json', sha256=sha(ROOT / 'experiment/reproduction.json')))
        for name in ('baseline_metrics', 'chemberta_metrics', 'chemprop_metrics',
                     'split_integrity', 'chemical_space_metrics', 'reinvent_chemberta_inference',
                     'heldout_enrichment', 'pareto_scenarios'):
            add(f'experiment/research_analysis/{name}.json', 'analysis', f'Supplemental DHODH evidence: {name}')
        add('experiment/integrity_20261213/ranking_audit.json', 'analysis',
            'State exclusions before Pareto analysis. Pose checks were performed later.')
        for item in chart_sources:
            path = (ROOT / item['path']).resolve()
            if not path.is_relative_to(ROOT) or sha(path) != item['sha256']:
                raise ValueError(f'Chart input changed: {path}')
        for item in index['selected_figures']:
            if sha(ROOT / item['path']) != item['sha256']:
                raise ValueError('Rebuild the figures before packaging')
        validation = load(ROOT / 'experiment/gnina_screen/final_validation.json')
        if not validation['all_states_present']:
            raise ValueError('Expanded docking coverage incomplete')
        # Retain the historical inputs unchanged. Date their claims in the run copy.
        for item in artifacts:
            if item['path'] not in {'experiment/target.json', 'experiment/results_summary.json', 'experiment/verification.json',
                                    'experiment/screening/selection_summary.json'}:
                continue
            original = ROOT / item['path']
            if sha(original) != item['sha256']:
                raise ValueError(f'Historical evidence changed: {original}')
            chart_sources.append(dict(path=item['path'], sha256=item['sha256']))
            data = load(original)
            if original.name == 'target.json':
                data['pdb'].update(docking_completed=True, preparation_status=(
                    'GNINA execution verified by final_validation.json. Coverage does not verify receptor protonation.'))
            if item['role'] == 'analysis_summary':
                data['status'] = 'Initial prioritization followed by GNINA docking and exploratory selection. See final_validation and chart_data.'
                data['remaining'] = [v for v in data['remaining'] if v not in
                                     ('GNINA candidate docking', 'final candidate selection integrating docking')]
            for section in [data, *[v for v in data.values() if isinstance(v, dict)]]:
                if isinstance(section.get('limits'), list):
                    section['limits'] = [v.replace('No GNINA predictions yet', 'Initial selection preceded GNINA docking')
                                         .replace('GNINA docking and protonation checks not performed',
                                                  'Original verification predates docking. Protonation requires separate validation.')
                                         for v in section['limits']]
            updated = dest / original.name
            write(updated, data)
            item.update(path=updated.relative_to(ROOT).as_posix(), sha256=sha(updated),
                        description='Historical screening stage reconciled with expanded docking coverage')
    add(f'report/orchestration/{run_id}/02_target_model.json', 'candidates', 'Audited final candidate selection and evidence links')
    for filename, role in [('03_molecular_diversity.json', 'diversity'),
                           ('04_visual_selection.json', 'visual_selection')]:
        add(f'report/orchestration/{run_id}/{filename}', role, f'Validated output from {filename}')
    import course_evidence as course
    from posthoc import STUDIES
    for name,path in STUDIES.items():
        add(path, 'posthoc', 'Post-selection evidence only: ' + name)
    add(course.PACKET, 'analysis', 'Course audit: target crosswalk, ID trace, model provenance and held-out ranking')
    add('experiment/validation_figures/evidence.json', 'analysis', 'Additional validation from frozen predictions, cross validation, assay separation, benchmarking, matched generation and docking controls')
    add('experiment/validation_figures/index.json', 'chart_data', 'Chart meanings, input definitions and verification hashes')
    registered_figures = {a['path']: a.get('sha256') for a in artifacts if a.get('role') == 'figure'}
    for figure in selected_visuals:
        path = figure['path']
        if path in registered_figures:
            if registered_figures[path] != figure.get('sha256'):
                raise ValueError(f'Selected figure hash differs from source manifest: {path}')
            continue
        if not figure.get('sha256') or not figure.get('description'):
            raise ValueError(f'New selected figure needs sha256 and description: {path}')
        entry = add(path, 'figure', figure['description'])
        if entry['sha256'] != figure['sha256']:
            raise ValueError(f'Selected figure hash changed: {path}')
        registered_figures[path] = entry['sha256']
    handoff_path = dest / '05_report_handoff.json'
    approved_evidence = []
    if handoff_path.is_file():
        handoff = load(handoff_path)
        if handoff.get('report_status') != 'ready_for_solar':
            raise ValueError('Only a ready_for_solar handoff can be packaged')
        if set(handoff.get('figure_paths', [])) != selected_figure_paths:
            raise ValueError('Handoff figure paths must match the visual-curation output')
        approved_evidence = handoff.get('approved_evidence', [])
        for item in approved_evidence:
            path = item['path']
            source = (ROOT / path).resolve()
            if not source.is_file() or not source.is_relative_to(ROOT):
                raise ValueError(f'Approved evidence path missing or unsafe: {path}')
            if sha(source) != item['sha256']:
                raise ValueError(f'Approved evidence hash changed: {path}')
        add(f'report/orchestration/{run_id}/05_report_handoff.json', 'report_handoff', 'Final Solar generation contract')
    write(dest / 'report_manifest.json', {'schema_version': 1, 'artifacts': artifacts,
          'source_manifest_sha256': sha(manifest_path), 'run_id': run_id,
          'chart_sources': chart_sources, 'approved_evidence': approved_evidence})
    print(dest / 'report_manifest.json')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('init')
    for command in ['audit', 'package', 'status']:
        p = sub.add_parser(command)
        p.add_argument('--run-id', required=True)
    p = sub.add_parser('record')
    p.add_argument('--run-id', required=True)
    p.add_argument('--stage', choices=STAGES, required=True)
    p.add_argument('--status', required=True,
                   choices=['pass', 'blocked', 'progress_only', 'ready_for_solar'])
    args = parser.parse_args()
    if args.command == 'init':
        init()
    elif args.command == 'audit':
        audit(args.run_id)
    elif args.command == 'record':
        record(args.run_id, args.stage, args.status)
    elif args.command == 'package':
        package(args.run_id)
    else:
        print(json.dumps(load(run_dir(args.run_id) / 'state.json'), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f'BLOCKED: {exc}')
