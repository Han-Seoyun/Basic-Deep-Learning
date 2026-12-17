"""Additional independent, equal-budget REINVENT4 comparisons. No model fitting."""
from pathlib import Path
import subprocess, hashlib, json, os, sys, shutil, tempfile
from importlib.metadata import version
HERE = (Path(__file__).resolve().parents[4] / "experiment" / "robustness")
EXP = HERE.parent
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def main(prior):
    if sha(prior) != '3bdf03adb4e77f21a1d344adcb8b2e18f06004cf9b9f276e412c5a7c4468ea31':
        raise ValueError("Wrong Mol2Mol checkpoint")
    for seed in (41, 73, 103):
        for tag,model,recipe in [('prior',EXP/'models/reinvent_pubchem.prior','sampling_config_portable.json'),
                                 ('mol2mol',prior,'seeded/sampling.json')]:
            target=HERE/'samples'/f'{tag}_{seed}'
            target.mkdir(parents=True,exist_ok=True)
            if (target/'provenance.json').exists():
                continue
            cfg=json.loads((EXP/'generated'/recipe).read_bytes())
            cfg['parameters'].update(model_file='model.prior',num_smiles=512,output_file='raw.csv')
            with tempfile.TemporaryDirectory() as td:
                work=Path(td)
                shutil.copyfile(model,work/'model.prior')
                if tag=='mol2mol':
                    shutil.copyfile(EXP/'generated/seeded/parent.smi',work/'parent.smi')
                (work/'config.json').write_text(json.dumps(cfg,indent=2),encoding='utf8')
                command=[sys.executable,'-c','from reinvent.Reinvent import main_script;main_script()','-s',str(seed),'-l','sampling.log','config.json']
                print(tag,seed,flush=True)
                subprocess.run(command,cwd=work,env=dict(os.environ,OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',PYTHONHASHSEED=str(seed),PYTHONUTF8='1'),check=True)
                for name in ['config.json','raw.csv']:
                    shutil.copyfile(work/name,target/name)
                lines=(work/'sampling.log').read_text(encoding='utf8',errors='replace').splitlines()
                (target/'sampling.log').write_text('\n'.join(line for line in lines if not any(k in line for k in ('User ', 'Reading run configuration', 'Users\\', 'DESKTOP-')))+'\n',encoding='utf8')
                (target/'provenance.json').write_text(json.dumps(dict(seed=seed,model_sha256=sha(model),raw_sha256=sha(target/'raw.csv'),versions={k:version(k) for k in ['reinvent','torch','rdkit']},threads=2),indent=2))
if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())