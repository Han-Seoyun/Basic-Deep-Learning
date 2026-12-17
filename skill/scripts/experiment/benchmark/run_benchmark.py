"""Run and assemble the frozen-model resource benchmark."""
import argparse,csv,json,subprocess,sys
from pathlib import Path
HERE=(Path(__file__).resolve().parents[4] / "experiment" / "benchmark"); ROOT=HERE.parents[1]; PY=Path(sys.executable)
def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--assemble-only',action='store_true'); args=parser.parse_args()
    jobs=[('extratrees','cpu'),('attentivefp','cpu'),('chemberta','cpu'),('chemberta','cuda'),('chemprop','cpu'),('chemprop','cuda')]; rows=[]
    for model,device in jobs:
        output=HERE/f'{model}_{device}.json'
        if not args.assemble_only: subprocess.run([str(PY),'-B',str(Path(__file__).with_name('benchmark_models.py')),'--model',model,'--device',device,'--output',str(output)],check=True,cwd=ROOT)
        if not output.is_file(): raise FileNotFoundError(output)
        rows.append(json.loads(output.read_text(encoding='utf-8')))
    expected={'ECFP ExtraTrees':.9734260193667215,'AttentiveFP ensemble (3 seeds)':1.0495885117235924,
              'Frozen ChemBERTa + Ridge':1.0126582669621256,'Chemprop D-MPNN':1.0801137935705485}
    if len({r['test_ids_sha256'] for r in rows})!=1 or any(r['n']!=253 or abs(r['rmse']-expected[r['model']])>5e-6 for r in rows):
        raise ValueError('Benchmark prediction or test-ID validation failed')
    summary={'scope':'Actual frozen-model inference on the identical 253-compound scaffold-held-out test set.',
             'interpretation':'Runtime and memory are machine-specific observations. Accuracy remains the locked held-out evaluation.',
             'unsupported':[{'model':'ECFP ExtraTrees','device':'cuda','reason':'The saved scikit-learn estimator has no CUDA inference path.'},
                            {'model':'AttentiveFP ensemble (3 seeds)','device':'cuda','reason':'The available DGL 1.1.2 Windows build reports that its CUDA Device API is not enabled; the original project configuration is CPU.'}],
             'models':rows}
    (HERE/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    fields=['model','device','n','capacity_value','capacity_unit','load_seconds','featurization_seconds','warmup_seconds','inference_median_seconds','throughput_median_molecules_per_second','peak_rss_mib','peak_rss_delta_mib','peak_cuda_allocated_mib','peak_cuda_delta_mib','rmse','checkpoint','checkpoint_sha256']
    with (HERE/'benchmark.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for r in rows:w.writerow({k:r[k] for k in fields})
if __name__=='__main__':main()
