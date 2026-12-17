"""Run GNINA on verified analogue states in separate fixed batches."""
from pathlib import Path
import subprocess,sys,concurrent.futures
root=Path(__file__).resolve().parents[2]/'experiment/analogue_evaluation/docking'
image='gnina/gnina@sha256:9da3dc61eef272cecb60798933a9a977d028c47024845fdf1f05a941ce5e25a2'
def run(i):
    cmd=['docker','run','--rm','--gpus','all','--network','none','-v',str(root)+':/work','-w','/work','--entrypoint','gnina',image,'--receptor','complex_H_review.pdb','--ligand',f'input{i}.sdf',*'--center_x 33.230 --center_y -11.4885 --center_z -23.122 --size_x 13.558 --size_y 21.719 --size_z 14.978 --seed 17 --exhaustiveness 8 --num_modes 9 --cnn_scoring rescore --cpu 4'.split(),'--out',f'poses{i}.sdf','--log',f'gnina{i}.log']
    with (root/f'console{i}.txt').open('xb') as f:
        subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,check=True)
    print('completed',i,flush=True)
if __name__=='__main__':
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        list(pool.map(run,sys.argv[1:] or ['0','1','2']))

