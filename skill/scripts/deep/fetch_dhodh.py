import requests,json,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
ROOT=Path.cwd().resolve()/'experiment'
BASE='https://www.ebi.ac.uk/chembl/api/data/'
def save(url,path,params=None):
 for attempt in range(4):
  try:
   r=requests.get(url,params=params,timeout=90);r.raise_for_status();path.write_bytes(r.content);return r
  except Exception:
   if attempt==3:raise
   time.sleep(2)
def main():
 jobs=[(BASE+'target/CHEMBL1966.json',ROOT/'raw/target_chembl.json'),(BASE+'status.json',ROOT/'raw/chembl_status.json'),('https://data.rcsb.org/rest/v1/core/entry/6J3B',ROOT/'raw/pdb_6J3B.json'),('https://files.rcsb.org/download/6J3B.pdb',ROOT/'structures/6J3B.pdb')]
 with ThreadPoolExecutor(max_workers=4) as ex:list(ex.map(lambda a:save(*a),jobs))
 for endpoint,key in [('activity','activities'),('assay','assays')]:
  records=[];offset=0
  while True:
   params={'target_chembl_id':'CHEMBL1966','limit':1000,'offset':offset}
   r=save(BASE+endpoint+'.json',ROOT/f'raw/{endpoint}_{offset}.json',params).json()
   records.extend(r[key]);print(endpoint,len(records),'/',r['page_meta']['total_count'],flush=True)
   if not r['page_meta']['next']:break
   offset+=1000
  (ROOT/f'raw/dhodh_{endpoint}.json').write_text(json.dumps(records))
if __name__=='__main__':main()
