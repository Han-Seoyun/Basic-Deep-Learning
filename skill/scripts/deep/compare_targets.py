import requests,json,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
ROOT=Path.cwd().resolve()/'experiment/raw';BASE='https://www.ebi.ac.uk/chembl/api/data/'
def get(path,params):
 for i in range(3):
  try:
   r=requests.get(BASE+path+'.json',params=params,timeout=60);r.raise_for_status();return r.json()
  except Exception:
   if i==2:raise
   time.sleep(2)
def work(name):
 data=get('target/search',{'q':name,'limit':100})
 candidates=[x for x in data['targets'] if x['organism']=='Homo sapiens' and x['target_type']=='SINGLE PROTEIN']
 results=[]
 for t in candidates[:6]:
  tid=t['target_chembl_id']
  a=get('activity',{'target_chembl_id':tid,'standard_type':'IC50','standard_relation':'=','standard_units':'nM','assay_type':'B','limit':1})
  results.append({'query':name,'id':tid,'name':t['pref_name'],'components':t['target_components'],'binding_exact_ic50_nm_rows':a['page_meta']['total_count']})
 print(name,[(x['id'],x['name'],x['binding_exact_ic50_nm_rows']) for x in results],flush=True)
 return results
with ThreadPoolExecutor(max_workers=4) as ex:
 results=list(ex.map(work,['dihydroorotate dehydrogenase','menin','lysine specific demethylase 1','ectonucleotide pyrophosphatase','wee1']))
(ROOT/'target_comparison_api.json').write_text(json.dumps(results,indent=2))
