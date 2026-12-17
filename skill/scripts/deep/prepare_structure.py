import json,hashlib,requests
from pathlib import Path
import numpy as np,pandas as pd
from rdkit import Chem
from rdkit.Chem import AllChem
ROOT=Path.cwd().resolve()/'experiment';p=ROOT/'structures/6J3B.pdb';lines=p.read_text().splitlines();lig=[];rec=[];atoms=[]
for line in lines:
 if not line.startswith(('ATOM  ','HETATM')):continue
 if line[16] not in [' ','A'] or line[21]!='A':continue
 if line[76:78].strip() in ['H','D']:continue
 res=line[17:20].strip()
 if res=='B5O':lig.append(line)
 elif line.startswith('ATOM  ') or res in ['FMN','ORO']:rec.append(line)
 if line.startswith('ATOM  '):atoms.append((res,line[22:26].strip(),line[12:16].strip(),np.array([float(line[30:38]),float(line[38:46]),float(line[46:54])])))
(ROOT/'structures/receptor_heavy_unprotonated.pdb').write_text('\n'.join(rec+['END'])+'\n')
(ROOT/'structures/reference_B5O.pdb').write_text('\n'.join(lig+['END'])+'\n')
xyz=np.array([[float(x[30:38]),float(x[38:46]),float(x[46:54])] for x in lig]);center=(xyz.max(0)+xyz.min(0))/2;size=xyz.max(0)-xyz.min(0)+8
contacts={}
for res,num,atom,pos in atoms:
 dist=float(np.linalg.norm(xyz-pos,axis=1).min())
 if dist<=5:contacts[(res,num)]=min(dist,contacts.get((res,num),99))
pd.DataFrame([{'residue':a,'number':b,'minimum_distance_A':v} for (a,b),v in contacts.items()]).to_csv(ROOT/'structures/pocket_residues_5A.csv',index=False)
r=requests.get('https://data.rcsb.org/rest/v1/core/chemcomp/B5O',timeout=60);r.raise_for_status();chem=r.json();(ROOT/'raw/ligand_B5O.json').write_text(json.dumps(chem))
smi=chem['rcsb_chem_comp_descriptor']['SMILES_stereo'];template=Chem.MolFromSmiles(smi)
ligmol=Chem.MolFromPDBBlock('\n'.join(lig+['END'])+'\n',removeHs=True)
ligmol=AllChem.AssignBondOrdersFromTemplate(template,ligmol)
with Chem.SDWriter(str(ROOT/'structures/reference_B5O.sdf')) as w:w.write(ligmol)
plan={'pdb':'6J3B','chain':'A','reference_ligand':'B5O A405','retained_cofactors':['FMN','ORO'],'removed':['water','B5O from receptor','LDA detergent','DMS','acetate','sulfate','ions'],'altloc':'blank or A','hydrogens':'removed; receptor protonation MUST be completed before GNINA','box_center_A':center.tolist(),'box_size_A':size.tolist(),'padding_each_side_A':4,'receptor_status':'heavy-atom extraction only, NOT a validated docking-ready receptor','gnina_status':'NOT RUN: no GNINA executable or Linux/CUDA execution environment on this Mac','redocking_required':True,'redocking_metric':'symmetry-corrected heavy atom RMSD to crystallographic B5O; no independent ligand alignment; receptor coordinates shared','redocking_target_A':2.0,'redocking_target_note':'heuristic quality gate, not proof of prospective screening validity','seeds':[17,29,43],'exhaustiveness':8,'num_modes':9,'cnn_scoring':'rescore','known_limitations':['no explicit structural-water sensitivity calculation','FMN/ORO bond order/charge and protein protonation must be checked in docking preparation','single receptor conformation'],'files_sha256':{x.name:hashlib.sha256(x.read_bytes()).hexdigest() for x in (ROOT/'structures').glob('*') if x.is_file()}}
(ROOT/'structures/docking_plan.json').write_text(json.dumps(plan,indent=2));print(plan)
