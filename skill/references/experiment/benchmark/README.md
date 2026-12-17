# Frozen-model resource benchmark

This folder benchmarks the four saved DHODH activity models on the same 253
scaffold-held-out compounds. Checkpoint loading, molecular featurization and
three repeated full-set inference measurements are recorded separately. One
complete held-out pass is used for warm-up. PyTorch uses two CPU threads. Peak RSS
is sampled every 5 ms and peak CUDA allocation is read from PyTorch. Both the
absolute process peak and the increase over the pre-inference baseline are saved. These are
local machine observations, not portable speed claims.

Run from `기말고사` with the original CPython 3.11 model environment:

```
python -B skill/scripts/experiment/benchmark/run_benchmark.py
```

Outputs include `benchmark.csv`, `summary.json`, and one full JSON record per
model/device. Checkpoint and ordered test-ID hashes protect the comparison.
RMSE is recomputed from benchmark predictions. ExtraTrees has no CUDA path.
AttentiveFP uses the original CPU configuration because the available DGL
1.1.2 Windows build has no CUDA Device API. ChemBERTa and Chemprop have both
CPU and CUDA observations. DGL 1.1.2 and DGL-LifeSci 0.3.2 were installed in
the existing model environment to load the original AttentiveFP checkpoint
without changing its architecture.
`run_benchmark.py --assemble-only` validates and combines already completed
per-model records without repeating measurements.
