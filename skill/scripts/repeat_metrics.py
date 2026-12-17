"""Read completed run directories only. Never start generation or approve a document."""
from pathlib import Path
import argparse
import hashlib
import json
import re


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
    conclusion=' '.join(doc['sections'][-2]['paragraphs']).replace(',','')
    decision=read(run/'final_decision.json')
    response=read(run/'final_response.json')
    first=response['choices'][0]
    verdict=json.loads(re.sub(r'^```(?:json)?\s*|\s*```$','',first['message']['content'].strip()))
    if (verdict!=decision or first['finish_reason']!='stop' or response['model']!=profile['model']
            or read(run/'final_request.json')['reasoning_effort']!='max'
            or not read(run/'attempt_history.json')[-1]['passed']):
        return False,False
    confirmed=decision['conclusion_ok'] is True and all(
        re.search(r'(?<!\d)'+re.escape(str(x))+r'(?!\d)',conclusion)
        for x in [inv['priority'],inv['six_objective'],inv['similarity_hits'],*inv['analogue_flow']])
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
            completed=0,approved=0,conclusion_confirmed=0,pending=0,no_complete_docx=0,unverified=0))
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
    for g in groups.values():
        for metric in ('approved','conclusion_confirmed'):
            g[metric+'_rate']=g[metric]/g['completed']
        g['repeated']=g['completed']>=2
    return dict(groups=list(groups.values()),excluded=rejected)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folders',nargs='*',type=Path)
    args=parser.parse_args()
    print(json.dumps(summarize(args.folders or sorted(Path('experiment/report_audit').glob('*/'))),
                     indent=2,ensure_ascii=False))
