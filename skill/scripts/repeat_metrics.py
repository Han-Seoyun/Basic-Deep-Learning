"""Read completed run directories only. Never start generation or approve a document."""
from pathlib import Path
import argparse
import hashlib
import json
import re

from runpy import run_path
conclusion_index = run_path(str(Path(__file__).parent / "deep/structure.py"))["conclusion_index"]


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(folder,record,profile):
    runs=list((folder/'runs').glob('*/document.json'))
    if len(runs)!=1:
        return False,False
    run=runs[0].parent
    prov=read(run/'provenance.json')
    if (prov.get('solar_profile')!=profile or prov.get('model_returned')!=profile['model']
            or any(digest(run/(key+'.json'))!=prov[key+'_sha256'] for key in ('document','bundle','attempt_history'))):
        return False,False
    doc=read(run/'document.json')
    inv=read(run/'bundle.json')['facts']['science_contract']['conclusion_invariants']
    conclusion=' '.join(doc['sections'][conclusion_index(doc['sections'])]['paragraphs']).replace(',','')
    decision=read(run/'final_decision.json')
    response=read(run/'final_response.json')
    first=response['choices'][0]
    verdict=json.loads(re.sub(r'^```(?:json)?\s*|\s*```$','',first['message']['content'].strip()))
    if (verdict!=decision or first['finish_reason']!='stop' or response['model']!=profile['model']
            or read(run/'final_request.json')['reasoning_effort']!='max'
            or not read(run/'attempt_history.json')[-1]['passed']):
        return False,False
    # A concise conclusion need not repeat the entire screening table.
    confirmed=(decision['conclusion_ok'] is True and
               re.search(r'(?<![A-Za-z0-9])'+re.escape(str(inv['priority']))+
                         r'(?![A-Za-z0-9])',conclusion) is not None)
    approved=(confirmed and decision['approve'] is True and not decision['issues']
              and record.get('approved') is True and record['status']=='approved'
              and record.get('solar_final_response_sha256')==digest(run/'final_response.json')
              and record.get('sha256')==read(run/'page_review.json')['docx_sha256']
              and record.get('final_verifier')==profile['model'])
    return approved,confirmed


def summarize(folders):
    groups={}
    seen=set()
    rejected=[]
    for folder in folders:
        try:
            meta=read(folder/'run_profile.json')
            profile=meta['profile']
            key=(meta['manifest_sha256'],profile['model'],profile['reasoning_effort'],profile['context_window'])
            delivery=read(folder/'delivery.json')
            if (key[1:]!=('solar-mini-4-5-261203','max','512K') or profile['context_policy']!='provider_max'
                    or delivery['status'] not in ('approved','pending','no_complete_docx')
                    or delivery.get('manifest_sha256',key[0])!=key[0]):
                raise ValueError('Profile mismatch')
            uid=(key,meta['run_id'])
            if uid in seen:
                continue
            seen.add(uid)
        except (OSError,KeyError,ValueError,TypeError,AttributeError):
            rejected.append(str(folder))
            continue
        g=groups.setdefault(key,dict(manifest=key[0],model=key[1],reasoning=key[2],context=key[3],
            completed=0,approved=0,conclusion_confirmed=0,pending=0,no_complete_docx=0,unverified=0,
            evidence_runs=0, evidence_signatures=[]))
        g['completed']+=1
        if delivery['status']!='approved':
            g[delivery['status']]+=1
        try:
            ok,confirmed=verify(folder,delivery,profile)
        except (OSError,KeyError,TypeError,ValueError,AttributeError,IndexError):
            ok=confirmed=False
        g['approved']+=int(ok)
        g['conclusion_confirmed']+=int(confirmed)
        g['unverified']+=int(delivery['status']=='approved' and not ok)
        if ok and delivery.get("course_index_sha256"):
            try:
                index=folder/"course_replay.json"
                evidence=read(index)
                if (digest(index)==delivery["course_index_sha256"] and evidence.get("core_matches") is True
                    and evidence.get("docx_sha256")==delivery["sha256"]):
                    g["evidence_runs"]+=1
                    g["evidence_signatures"].append(evidence["evidence_sha256"])
            except (OSError,KeyError,ValueError,TypeError):
                pass
    for g in groups.values():
        for metric in ('approved','conclusion_confirmed'):
            g[metric+'_rate']=g[metric]/g['completed']
        g['repeated']=g['completed']>=2
        g['same_candidate_stage_tables']=(len(set(g['evidence_signatures']))==1
            if g['evidence_runs']>=2 and g['evidence_runs']==g['approved'] else None)
    return dict(groups=list(groups.values()),excluded=rejected)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folders',nargs='*',type=Path)
    args=parser.parse_args()
    print(json.dumps(summarize(args.folders or sorted(Path('experiment/report_audit').glob('*/'))),
                     indent=2,ensure_ascii=False))
