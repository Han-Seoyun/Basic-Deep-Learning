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
    if set(selected['figures'])!=set(figures):
        raise ValueError('Figure registry differs from the approved handoff')
    if 'experiment/validation_figures/evidence.json' not in selected:
        raise ValueError('Missing independently checked evidence')
    # writing.md beyond this marker is included once as the final user constraints.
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
    return json.dumps(selected,ensure_ascii=False,separators=(',',':'),allow_nan=False),'\n'.join(parts)
