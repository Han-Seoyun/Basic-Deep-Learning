"""Project-specific input projection. The original manifests/hashes remain authoritative."""
from pathlib import Path
import json


def solar_policy(markdown):
    """Project all paragraphs in a single explicit policy block, never host instructions."""
    start,end='<!-- SOLAR:BEGIN -->','<!-- SOLAR:END -->'
    if markdown.count(start)!=1 or markdown.count(end)!=1 or markdown.index(start)>=markdown.index(end):
        raise ValueError('Expected exactly one ordered Solar policy block in skill/SKILL.md')
    policy=markdown.split(start,1)[1].split(end,1)[0].strip()
    required=('solar-mini-4-5-261203','reasoning_effort=max','512K','11pt','20쪽','Matplotlib','인용','선별')
    if any(word not in policy for word in required):
        raise ValueError('Missing Solar policy setting or manuscript requirement')
    return policy


def report_title(policy):
    """Read the user-specified title from the same policy sent to Solar."""
    prefix, suffix = '고정 보고서 제목은 「', '」이다.'
    titles = [line[len(prefix):-len(suffix)].strip() for line in policy.splitlines()
              if line.startswith(prefix) and line.endswith(suffix)]
    if len(titles) != 1 or not titles[0]:
        raise ValueError('Expected one fixed report title in the Solar policy')
    return titles[0]


def project(records, inherited, figures):
    # Exclude pilot runs, logs, duplicated handoff metadata and binary paths.
    selected = {}
    for row in records:
        path, role = row['path'],row['role']
        name=Path(path).name
        if role=='figure':
            continue
        if role=='visual_selection':
            items=json.loads(row['content'])['selected_figures']
            selected['figures']={x['path']:x['description'] for x in items}
        elif path=='experiment/figures/dhodh/index.json':
            selected['figure_summary']=json.loads(row['content'])['summary']
        elif role=='candidates':
            obj=json.loads(row['content'])
            selected['model_decisions']={k:obj[k] for k in ('target_rationale','model_roles','selection_flow')}
        elif role=='diversity' and name=='03_molecular_diversity.json':
            obj=json.loads(row['content'])
            selected['generation_scope']={k:obj[k] for k in ('libraries','claim_limits','novelty_comparisons')}
        elif role=='report_handoff':
            selected['assignment']=json.loads(row['content'])['section_budget']
        elif role in ('target','target_comparison','model_methods') or name in {
            'course_evidence.json','chembl_status.json','diversity_summary.json','chemberta_metrics.json','chemprop_metrics.json',
            'split_integrity.json','pareto_scenarios.json','replay_summary.json','evidence.json'} or path in {
            'experiment/expanded_screen/filters/summary.json','experiment/generated/seeded/summary.json',
            'experiment/analogue_evaluation/summary.json','experiment/generated/seeded/environment.json'}:
            selected[path if path.startswith(('experiment/', 'skill/references/experiment/')) else name] = (
                json.loads(row['content']) if name.endswith('.json') else row['content'])
    # This frozen target record predates screening. Project only the structural
    # metadata, with FMN and orotate separated according to the reaction.
    target = selected.get('target.json', {})
    pdb = target.get('pdb', {})
    if pdb.get('id') == '6J3B':
        components = pdb.get('cofactors', [])
        if 'ORO' in components:
            pdb['cofactors'] = [x for x in components if x != 'ORO']
            pdb['bound_reaction_product'] = 'ORO (orotate)'
    if set(selected['figures'])!=set(figures):
        raise ValueError('Figure registry differs from the approved handoff')
    if 'experiment/validation_figures/evidence.json' not in selected:
        raise ValueError('Missing independently checked evidence')
    # Verify the full reference set. Only the two author-facing SKILL blocks go to the system role.
    keep={'SKILL.md','references/common/guide.md','references/common/scientific-writing.md',
          'references/deep/screening.md',
          'references/deep/writing.md'}
    parts=[]
    for item in inherited.split('FILE: '):
        if item.startswith('SKILL.md\n'):
            # Only authorship rules belong in the Solar context, never host invocation steps.
            contract=solar_policy(item)
            start, end = '<!-- DRAFT:BEGIN -->', '<!-- DRAFT:END -->'
            if item.count(start) != 1 or item.count(end) != 1 or item.index(start) >= item.index(end):
                raise ValueError('Missing or ambiguous Solar draft instructions')
            draft = item.split(start, 1)[1].split(end, 1)[0].strip()
            parts.append('FILE: SKILL.md\n'+contract+'\n'+draft+'\n')
        elif item.split('\n',1)[0] in keep:
            parts.append('FILE: '+item.split('## JSON output constraints')[0])
    if len(parts)!=len(keep) or {p.splitlines()[0] for p in parts}!={'FILE: '+k for k in keep}:
        raise ValueError('Missing authoritative skill instructions')
    return json.dumps(selected,ensure_ascii=False,separators=(',',':'),allow_nan=False),next(p for p in parts if p.startswith('FILE: SKILL.md\n'))

def course_focus(trace):
    """Forward the missing context only. The numeric ledger is already in course."""
    target = trace["target_and_structure"]
    failures = trace["failures_and_exclusions"]
    generated = trace["mol2mol_evaluation"]
    exceptions = generated["dock_exceptions"]
    extra = sum(r["dock_status"] == "supplement_original_SMILES" for r in exceptions)
    total = generated["evaluation_counts"]["dock_available"]["molecules"]
    return {
        "target": {k:target[k] for k in ("disease", "target", "action", "uniprot", "species",
                                        "pdb", "chain", "mutation", "resolution_A", "reference_ligand")},
        "failures": {
            **{k:failures[k] for k in ("rule", "input_failure_messages", "preparation_exclusion_reasons", "filter_failures")},
            "sanitization": {k:v for k,v in failures["gnina_sanitization"].items() if k != "state_ids"},
        },
        "generation": {
            **{k:generated[k] for k in ("parent","criteria","dock_exceptions","evaluation_counts",
                                         "requested","valid","invalid","unique_nonparent")},
            "docking_coverage": {"standard":total-extra, "supplementary":extra,
                                 "combined":total, "untested":generated["unique_nonparent"]-total},
        },
    }


def draft_sources(bundle, *, reduced=False):
    """Project the frozen file bundle once. Never pass a second copy of the course and study records."""
    if not bundle.get('table_registry'):
        return bundle['evidence'] + '\n' + json.dumps(bundle.get('figures', []), ensure_ascii=False)
    raw = json.loads(bundle['evidence'])
    validation = raw['experiment/validation_figures/evidence.json']
    result = {
        'target': {k:v for k,v in raw['target.json'].items() if k!='sources'},
        'criteria': raw['experiment/expanded_screen/filters/summary.json']['criteria'],
        'descriptors': raw['figure_summary']['descriptors'],
        'hardware': validation['hardware'],
        'benchmark': [{k:row[k] for k in ('model','device','n','inference_median_seconds',
                                         'peak_rss_mib','peak_cuda_allocated_mib')}
                      for row in validation['benchmark']],
        'samplings_mean_3_seeds': validation['research']['samplings_mean_3_seeds'],
        'figures': raw['figures'],
    }
    # Structure-download metadata predates the completed docking experiment.
    if "pdb" in result["target"]:
        result["target"]["pdb"] = {k:v for k,v in result["target"]["pdb"].items()
                                   if k not in ("preparation_status","docking_completed")}
    if not reduced:
        for key in ('experiment/generated/seeded/summary.json','experiment/research_analysis/split_integrity.json',
                    'experiment/models/gnn_config.json','experiment/target_comparison.csv'):
            result[key] = raw[key]
        # The raw summary's same_scaffold counts molecules, not scaffold types.
        # The unambiguous, recalculated quantities are in decision_evidence.
        key = 'experiment/generated/seeded/summary.json'
        result[key] = {k:v for k,v in result[key].items() if k not in ('same_scaffold','distinct_nonempty_scaffolds')}
    return json.dumps(result,ensure_ascii=False,separators=(',',':'),allow_nan=False)
