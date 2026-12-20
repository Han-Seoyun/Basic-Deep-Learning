"""Isolate the two submission directories for offline replay. No generation endpoint."""
from pathlib import Path
import hashlib,json,tempfile,os,shutil,sys,subprocess,time
from workspace_space import choose_temp_parent, isolated_environment
ROOT=Path(__file__).resolve().parents[2]
def digest(p):
    with p.open('rb') as h:
        return hashlib.file_digest(h,'sha256').hexdigest()
def guarded_environment(root, parent):
    """Keep the source tree off limits even if the clone and TMP share a parent."""
    root, parent = Path(root).resolve(), Path(parent).resolve()
    if parent.is_relative_to(root):
        raise ValueError('Isolated workspace cannot be inside the submitted tree')
    guard = parent / 'guard'
    guard.mkdir()
    (guard / 'sitecustomize.py').write_text("""import os,sys
zone=os.path.normcase(os.environ['DENY_SOURCE'])
def audit(event,args):
    if event in ('socket.connect','socket.getaddrinfo'):
        raise RuntimeError('Network in offline preparation')
    if event in ('open','os.listdir','os.scandir') and args and isinstance(args[0],(str,bytes)):
        p=os.path.normcase(os.path.abspath(os.fsdecode(args[0])))
        if p==zone or p.startswith(zone+os.sep):
            raise RuntimeError('Read from original workspace: '+p)
sys.addaudithook(audit)
os.environ['DHODH_ISOLATED_AUDIT']='1'
""",encoding='utf8')
    env={k:v for k,v in os.environ.items() if not k.startswith(('UPSTAGE','DHODH','PYTHONPATH','OPENAI_'))}
    env.update(DHODH_PREPARATION_ROOT=str(parent/'submission'),PYTHONPATH=str(guard),
               PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',DENY_SOURCE=str(root))
    return isolated_environment(env,parent)


def run():
    before={p.name:digest(p) for p in (ROOT/'report').glob('*.docx')}
    started=time.monotonic()
    with tempfile.TemporaryDirectory(prefix='dhodh_only_',dir=choose_temp_parent(ROOT)) as parent:
        work=Path(parent)/'submission'
        for name in ['skill','experiment']:
            shutil.copytree(ROOT/name,work/name,ignore=shutil.ignore_patterns('report_audit','__pycache__','.venv','*.pyc','.env','.git'))
        if set(p.name for p in work.iterdir())!={'skill','experiment'}:
            raise ValueError('Unexpected input')
        env=guarded_environment(ROOT,parent)
        subprocess.run([sys.executable,'-B','-c',"import os;assert os.environ.get('DHODH_ISOLATED_AUDIT')=='1'"],cwd=work,env=env,check=True)
        subprocess.run([sys.executable,'-B','skill/scripts/check_opencode.py'],cwd=work,env=env,
                       check=True,stdout=subprocess.DEVNULL)
        recovery=subprocess.run([sys.executable,'-B','skill/scripts/recover_derived.py'],cwd=work,
            env=dict(env,DHODH_ISOLATED_SUBMISSION=str(work)),capture_output=True,check=True)
        recovery_info=json.loads(recovery.stdout)
        if recovery_info['status'] not in ('clean','recovered'):
            raise ValueError('Offline replay failed to validate the isolated inputs')
        cmd=[sys.executable,'-B','skill/scripts/reproduce.py']
        proc=subprocess.run(cmd,cwd=work,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',errors='replace')
        if proc.returncode:
            print(proc.stdout[-3000:])
            raise SystemExit(proc.returncode)
        test=[sys.executable,'-B','-m','unittest','discover','-s','skill/scripts/deep','-p','test_final*.py']
        subprocess.run(test,cwd=work,env=env,stdout=sys.stderr,check=True)
        report=work/'report'
        runs=list((report/'orchestration').glob('*/prepared_request.json'))
        if len(runs)!=1 or list(report.rglob('*.docx')) or list(report.rglob('response.json')):
            raise ValueError('Expected exactly one offline request and no authored output')
        subprocess.run([sys.executable,'-B','skill/scripts/deep/report.py','verify-prepared',
                        '--harness-run',runs[0].parent.name],cwd=work,env=env,check=True)
        req=json.loads(runs[0].read_bytes())
        b=json.loads((runs[0].parent/'preflight.json').read_bytes())
        audit=json.loads((runs[0].parent/'01_evidence_audit.json').read_bytes())
        policy=(work/'skill/SKILL.md').read_text(encoding='utf8').split('<!-- SOLAR:BEGIN -->')[1].split('<!-- SOLAR:END -->')[0].strip()
        if (req['messages'][0]['content'].count(policy)!=1 or b['solar_policy']!=policy
                or any(t in req['messages'][0]['content'] for t in ('UPSTAGE_API_KEY','새 에이전트 실행','변경한 지침 파일'))):
            raise ValueError('Incomplete author instructions or leaked host instructions')
        title = "인간 DHODH 표적 가상 스크리닝을 통한 급성 골수성 백혈병 치료 후보물질 선별"
        if b.get('report_title') != title or req['messages'][0]['content'].count(title) != 1:
            raise ValueError('Fixed title missing from the isolated author request')
        table_ids = {'initial','followup','oof','candidates','order','ablation','controls','adme','model_card'}
        if (set(b.get('table_registry', {})) != table_ids
                or 'table_id' not in req['messages'][0]['content']
                or '최종 표 배치 규칙' not in req['messages'][-1]['content']
                or not all('"'+key+'":' in req['messages'][-1]['content'] for key in table_ids)):
            raise ValueError('Missing evidence table bindings in the actual Solar request')
        if not json.loads(b['evidence']).get('skill/references/experiment/target_decision.md'):
            raise ValueError('Missing relocated target decision in the Solar evidence')
        course=json.loads(b['evidence'])['experiment/source_review/course_evidence.json']
        if (b['facts'].get('course')!=course or len(course['flow'])!=15 or len(course['model_registry'])!=7
                or 'experiment/ranking_study/holdout_enrichment.png' not in b['figures']
                or req['model']!='solar-mini-4-5-261203' or req['reasoning_effort']!='max'):
            raise ValueError('Actual Solar packet lacks the verified course contract')
        profile=json.loads((work/'skill/assets/solar-profile.json').read_bytes())
        full='\n'.join(m['content'] for m in req['messages'])
        if ("실험 과정의 시행착오와 개선 결과" not in req["messages"][-1]["content"]
                or b["facts"]["course_focus"]["generation"]["docking_coverage"] !=
                {"standard":259, "supplementary":2, "combined":261, "untested":1}
                or b["facts"]["course_focus"]["failures"]["filter_failures"]["initial_REINVENT_invalid"] != 53
                or b["facts"]["course_focus"]["generation"]["invalid"] != 15):
            raise ValueError("Missing or inconsistent evidence for the post-conclusion experiment note")
        mapping=json.loads((work/'experiment/selection_trace/course_sources.json').read_bytes())
        if set(mapping["tables"]) != table_ids or set(mapping["figures"]) != set(b["figures"]):
            raise ValueError("Course source map differs from the actual Solar registries")
        for field in ("model_card","course_focus"):
            if json.dumps(b["facts"][field],ensure_ascii=False) not in full:
                raise ValueError("Missing course evidence in actual request: "+field)
        from course_audit import exhibits
        fixture = {"sections":[{"tables":list(b["table_registry"].values()),
            "figures":[{"path":path} for path in b["figures"]]},
            {"paragraphs":[b["facts"]["final_candidate"]["id"]]}, {}]}
        proof = exhibits(fixture,b,mapping,{})
        if not proof["core_matches"] or proof["linked_tables"]!=len(table_ids) or proof["linked_figures"]!=len(b["figures"]):
            raise ValueError("Registered output values cannot be traced to their inputs")
        # Budget the post-conclusion docking evidence separately and require exactly
        # one verbatim copy. Keep the original cap on all remaining input.
        note = json.dumps(b["facts"]["course_focus"]["generation"], ensure_ascii=False)
        if full.count(note) != 1 or len(note) > 1200:
            raise ValueError("Missing, duplicated or oversized docking recovery evidence")
        if len(full) - len(note) > 60000 or full.count('"candidate_comparison":') != 1:
            raise ValueError('Repeated study records or unbounded author input')
        if (profile['context_window']!='512K' or req['max_tokens']!=profile['draft_tokens']
                or any(t not in full for t in ('512K','population_audit','B5O','0.723161','논증과 교정의 공통 기준'))
                or 'solar-pro4-260806' in full or 'Solar Pro 4' in full):
            raise ValueError('Inconsistent Mini MAX prompt, population or model policy')
        from posthoc import STUDIES, CHARTS
        for k,path in STUDIES.items():
            record=json.loads((work/path).read_bytes())
            if b['facts']['posthoc'][k]!=record or b['hashes'][path]!=digest(work/path):
                raise ValueError('Unlinked study: '+k)
        if not set(CHARTS)<=set(b['figures']) or any(x not in full for x in (
                '과제 목표 3·4','결론의 연구 논리','완료된 계산 평가와 후속 실측','original_ProLIF',
                'DHODH gene effect','M2M_0023','AttentiveFP_enumerated_isomers')):
            raise ValueError('Missing study or decision guidance')
        decision=b['facts']['decision_evidence']
        if (len(b['table_registry']['adme']['rows']) != 3
                or b['table_registry']['initial']['columns'][-1] != '기준'
                or any(t not in full for t in ('generation_sets','final_analogue_structure_units',
                                                'activity_model_gap','7.209571','CYP2D6','주 활성'))):
            raise ValueError('Missing linked comparisons in the author request')
        for path in decision['sources'].values():
            if b['hashes'].get(path)!=digest(work/path):
                raise ValueError('Missing decision source hash: '+path)
        pdb=json.loads(b['evidence'])['target.json']['pdb']
        if ('ORO' in pdb['cofactors'] or 'orotate' not in pdb['bound_reaction_product']
                or 'GroupShuffleSplit' not in full or '학습 분할은 GroupKFold' in full
                or json.dumps(decision,ensure_ascii=False) not in full):
            raise ValueError('Incorrect projected scientific interpretation or missing decisions')
        if not audit['gate_final_report'] or b['missing_roles']:
            raise ValueError('Failed audit')
        assert len(before)==len(list((ROOT/'report').glob('*.docx')))
        assert all(digest(ROOT/'report'/name)==h for name,h in before.items())
        print(json.dumps(dict(inputs=['skill','experiment'],network_blocked=True,original_project_access_blocked=True,
                 recovered_inputs=recovery_info.get('repaired',[]),
                 replay_seconds=round(time.monotonic()-started,2),python=sys.version.split()[0], 
                 provider_context=profile['context_window'],max_tokens=req['max_tokens'],model=req['model'],reasoning_effort=req['reasoning_effort'], figures=len(b['figures']),
                 verified_files=len(json.loads((work/'experiment/reproduction.json').read_bytes())['files']),
                 input_manifest_sha256=digest(work/'experiment/reproduction.json'),
                 policy_sha256=b['solar_policy_sha256'],paid_request_precheck=True,audit_passed=True,offline_correction_simulation=True,generated_reports=0,prior_reports_unchanged=len(before),
                 request_characters=sum(len(m['content']) for m in req['messages']),
                 request_sha256=digest(runs[0]),request_roles=[m['role'] for m in req['messages']]),
                 ensure_ascii=False,indent=2))
if __name__=='__main__':
    run()