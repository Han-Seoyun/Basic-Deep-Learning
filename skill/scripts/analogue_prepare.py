from pathlib import Path
import pandas as pd,numpy as np,json
base=Path(__file__).resolve().parents[2]/'experiment/analogue_evaluation/docking'
cfg={'ph':[7.4,7.4],'seed':20261123,'max_states':2}
from concurrent.futures import ProcessPoolExecutor
from rdkit import Chem
from rdkit.Chem import AllChem
from rdkit.Chem.MolStandardize import rdMolStandardize as std
from rdkit.Chem.EnumerateStereoisomers import EnumerateStereoisomers,StereoEnumerationOptions
from dimorphite_dl import protonate_smiles
import hashlib,csv,json
def prepare(row):
 pid,s=row;results=[]; errors=[]
 try:
  m=Chem.MolFromSmiles(s)
  # Select one canonical tautomer while retaining specified stereochemistry.
  enum=std.TautomerEnumerator(); enum.SetRemoveSp3Stereo(False);enum.SetRemoveBondStereo(False)
  taut=enum.Canonicalize(m)
  prot=protonate_smiles(Chem.MolToSmiles(taut),ph_min=cfg['ph'][0],ph_max=cfg['ph'][1],max_variants=16)
  states=set()
  for p in sorted(prot):
   pm=Chem.MolFromSmiles(p)
   if pm is None:continue
   opts=StereoEnumerationOptions(onlyUnassigned=True,unique=True,maxIsomers=2,rand=cfg['seed'])
   for iso in EnumerateStereoisomers(pm,options=opts):states.add(Chem.MolToSmiles(iso))
  for i,ss in enumerate(sorted(states)[:cfg['max_states']],1):
   h=Chem.AddHs(Chem.MolFromSmiles(ss)); params=AllChem.ETKDGv3()
   params.randomSeed=int(hashlib.sha256((pid+ss+str(cfg['seed'])).encode()).hexdigest()[:7],16);params.numThreads=1;params.timeout=6
   if AllChem.EmbedMolecule(h,params)!=0:
    params.useRandomCoords=True
    if AllChem.EmbedMolecule(h,params)!=0: errors.append(ss+' embed_failed');continue
   if not AllChem.MMFFHasAllMoleculeParams(h):errors.append(ss+' no_MMFF');continue
   status=AllChem.MMFFOptimizeMolecule(h,mmffVariant='MMFF94s',maxIters=1000)
   coords=h.GetConformer().GetPositions()
   if status!=0 or not np.isfinite(coords).all() or np.linalg.matrix_rank(coords-coords.mean(0))!=3:errors.append(ss+' geometry_failed');continue
   state_id=f'{pid}_s{i}';h.SetProp('_Name',state_id)
   results.append((state_id,ss,Chem.GetFormalCharge(h),len(states),Chem.MolToMolBlock(h)))
  if not results and not errors:errors.append('no_protomer')
 except Exception as exc:errors.append(repr(exc))
 return pid,results,errors

def verify():
 import os
 os.chdir(base)
 x=pd.read_csv(base/'selected.csv'); states=pd.read_csv(base/'states.csv')
 assert x.id.is_unique and x.canonical_smiles.is_unique and states.state_id.is_unique
 ref=next(iter(Chem.SDMolSupplier('reference_B5O.sdf')))
 assert Chem.MolToSmiles(ref) not in set(x.canonical_smiles)
 def stereo_topology(m):
  # Preserve tetrahedral tags and element/isotope identity while allowing pH/tautomer bond changes.
  rw=Chem.RWMol()
  for atom in m.GetAtoms():
   a=Chem.Atom(atom.GetAtomicNum());a.SetIsotope(atom.GetIsotope());a.SetChiralTag(atom.GetChiralTag());rw.AddAtom(a)
  for bond in m.GetBonds():rw.AddBond(bond.GetBeginAtomIdx(),bond.GetEndAtomIdx(),Chem.BondType.SINGLE)
  mol=rw.GetMol();mol.UpdatePropertyCache(strict=False);return mol
 parent_mols={r.id:Chem.MolFromSmiles(r.canonical_smiles) for r in x.itertuples()}
 parents={key:stereo_topology(m) for key,m in parent_mols.items()}
 def retains_double_stereo(parent,state,mapping):
  ez={Chem.BondStereo.STEREOE,Chem.BondStereo.STEREOZ,Chem.BondStereo.STEREOTRANS,Chem.BondStereo.STEREOCIS}
  trans={Chem.BondStereo.STEREOE,Chem.BondStereo.STEREOTRANS}
  for bond in parent.GetBonds():
   if bond.GetStereo() not in ez:continue
   begin,end=mapping[bond.GetBeginAtomIdx()],mapping[bond.GetEndAtomIdx()]
   b=state.GetBondBetweenAtoms(begin,end)
   if b.GetStereo() not in ez:return False
   left=[mapping[i] for i in bond.GetStereoAtoms()]
   right=list(b.GetStereoAtoms())
   if b.GetBeginAtomIdx()!=begin:right.reverse()
   flips=sum(a!=c for a,c in zip(left,right))
   if (bond.GetStereo() in trans)^(b.GetStereo() in trans)^bool(flips%2):return False
  return True
 ids=[];bad=[]
 with Chem.SDWriter('verified.sdf') as w:
  for i,m in enumerate(Chem.SDMolSupplier('library.sdf',removeHs=False)):
   r=states.iloc[i]
   if m is None:bad.append((r.state_id,'SDF parse'));continue
   assert m.GetProp('_Name')==r.state_id and m.GetProp('parent_id')==r.id
   heavy=Chem.RemoveHs(m)
   topology=stereo_topology(heavy);parent_top=parents[r.id]
   if topology.GetNumAtoms()!=parent_top.GetNumAtoms() or not topology.HasSubstructMatch(parent_top,useChirality=True):
    bad.append((r.state_id,'parent heavy topology or specified tetrahedral stereo changed'));continue
   mapping=topology.GetSubstructMatch(parent_top,useChirality=True)
   if not retains_double_stereo(parent_mols[r.id],heavy,mapping):
    bad.append((r.state_id,'specified parent double-bond geometry unresolved'));continue
   if Chem.MolToSmiles(heavy)!=r.state_smiles:
    bad.append((r.state_id,'roundtrip connectivity or stereochemistry mismatch'));continue
   conf=m.GetConformer(); coords=conf.GetPositions()
   if not conf.Is3D() or not np.isfinite(coords).all():bad.append((r.state_id,'coordinates'));continue
   if Chem.GetFormalCharge(m)!=r.charge:bad.append((r.state_id,'charge'));continue
   ids.append(r.state_id);w.write(m)
 assert len(ids)+len(bad)==len(states)
 pd.DataFrame(bad,columns=['state_id','reason']).to_csv(base/'verification_excluded.csv',index=False)
 v=states[states.state_id.isin(ids)].merge(x[['id','source','canonical_smiles','scaffold']],on='id',validate='many_to_one')
 v.to_csv(base/'verified_states.csv',index=False)
 good=x[x.id.isin(v.id)]
 good.to_csv(base/'verified_parents.csv',index=False)
 print(len(x),len(states),len(ids),len(good),bad)
 parts=[[] for i in range(3)]
 for i,block in enumerate((base/'verified.sdf').read_text().split('$$$$\n')):
  if block.strip():parts[i%3].append(block+'$$$$\n')
 for i,part in enumerate(parts): (base/f'input{i}.sdf').write_text(''.join(part),newline='\n')
if __name__=='__main__':
 x=pd.read_csv(base.parents[1]/'generated/seeded/analogues.csv').rename(columns={'smiles':'canonical_smiles'})
 assert len(x)==262 and x.canonical_smiles.is_unique and x.scaffold.nunique()==104
 x['id']=x.first_raw_row.map(lambda n:f'M2M_{n:04d}')
 x['source']='Mol2Mol'
 x.to_csv(base/'selected.csv',index=False)
 with ProcessPoolExecutor(6) as pool,open(base/'library.sdf','w') as sdf,open(base/'states.csv','w',newline='') as f,open(base/'state_failures.csv','w',newline='') as fail:
  w=csv.writer(f);w.writerow(['id','state_id','state_smiles','charge','enumerated_before_final_cap']);bad=csv.writer(fail);bad.writerow(['id','error'])
  for pid,states,errors in pool.map(prepare,list(zip(x.id,x.canonical_smiles))):
   for sid,ss,charge,n,block in states:
    sdf.write(block+'>  <parent_id>\n'+pid+'\n\n>  <state_smiles>\n'+ss+'\n\n$$$$\n');w.writerow([pid,sid,ss,charge,n])
   for err in errors:bad.writerow([pid,err])

 verify()
