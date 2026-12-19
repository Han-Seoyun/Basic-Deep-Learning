"""Optional full study refresh, separate from offline report generation. Use a scratch checkout."""
import argparse
import subprocess
import sys
import tempfile
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[4]
SCRIPTS=Path(__file__).resolve().parent
SUB=SCRIPTS.relative_to(ROOT).as_posix()
EXP=ROOT/'experiment'


def run(*cmd):
    subprocess.run(list(map(str,cmd)),cwd=ROOT,check=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--admet-python',required=True,help='Python with ADMET-AI 2.0.1')
    args=parser.parse_args()
    run(sys.executable,'-B',SCRIPTS/'panel.py','prepare')
    run('docker','run','--rm','-v',f'{ROOT}:/project','-w','/project',
        'dhodh-validation:20261216','python','-B',SUB+'/panel.py','activity')
    controls=json.loads((EXP/'docking_controls/metadata.json').read_bytes())
    options=controls['gnina']
    run('docker','run','--rm','--gpus','all','--mount',f'type=bind,source={EXP},target=/exp',
        controls['gnina_image'],'gnina','--receptor','/exp/docking_controls/complex_H_review.pdb',
        '--ligand','/exp/candidate_context/input.sdf','--out','/exp/candidate_context/poses.sdf',
        '--autobox_ligand','/exp/docking_controls/reference_B5O.sdf','--autobox_add',options['autobox_add_A'],
        '--seed',options['seed'],'--exhaustiveness',options['exhaustiveness'],
        '--num_modes',options['num_modes'],'--cnn_scoring','rescore')
    with tempfile.TemporaryDirectory() as d:
        run(args.admet_python,'-B','skill/scripts/deep/predict_admet.py',
            '--input','experiment/candidate_context/panel.csv','--output-dir',d)
        run(sys.executable,'-B',SCRIPTS/'analyze.py','--admet',Path(d)/'predictions.csv')
    run(sys.executable,'-B',SCRIPTS/'figure.py')
    run(sys.executable,'-B',SCRIPTS/'analyze.py','--check')


if __name__=='__main__':
    main()

