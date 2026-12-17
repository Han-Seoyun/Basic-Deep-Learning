import argparse
from rdkit import Chem
from pathlib import Path
base=Path(__file__).resolve().parents[4]
parser=argparse.ArgumentParser(description='Historical GNINA gap utility; requires the archived predock input explicitly.')
parser.add_argument('--predock-dir',type=Path,required=True,help='Directory containing verified.sdf')
predock=parser.parse_args().predock_dir.expanduser().resolve()
src=predock/'verified.sdf'; out=base/'experiment'/'gnina_screen'/'all_verified_states.sdf'; rem=base/'experiment'/'gnina_screen'/'remaining_states.sdf'
if not src.is_file(): raise FileNotFoundError(src)
def read(p):
 with p.open('rb') as f: return [m for m in Chem.ForwardSDMolSupplier(f,removeHs=False,sanitize=False) if m]
ins=read(src); done={m.GetProp('_Name') for m in read(out)}
miss=[m for m in ins if m.GetProp('_Name') not in done]
with rem.open('w',encoding='utf-8') as f:
 for m in miss: f.write(Chem.MolToMolBlock(m)+f'>  <parent_id>\n{m.GetProp("parent_id")}\n\n>  <state_smiles>\n{m.GetProp("state_smiles")}\n\n$$$$\n')
print('input',len(ins),'completed',len(done),'remaining',len(miss),'unique missing IDs',len({m.GetProp('_Name') for m in miss}))
