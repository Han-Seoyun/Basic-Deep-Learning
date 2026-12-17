"""Portable wrapper: uses the saved prior; requires installed REINVENT4."""
import argparse,json,subprocess,shutil
from pathlib import Path
root=Path.cwd().resolve()
ap=argparse.ArgumentParser();ap.add_argument('--executable',default='reinvent');args=ap.parse_args()
config={'run_type':'sampling','device':'cpu','parameters':{'model_file':str(root/'experiment/models/reinvent_pubchem.prior'),'output_file':str(root/'experiment/generated/reinvent_raw.csv'),'num_smiles':2000,'unique_molecules':False,'randomize_smiles':False,'isomeric_smiles':True}}
p=root/'experiment/generated/sampling_config.json';p.write_text(json.dumps(config,indent=2))
subprocess.run([args.executable,'-s','20261116','-l',str(root/'experiment/generated/reinvent.log'),str(p)],check=True)
