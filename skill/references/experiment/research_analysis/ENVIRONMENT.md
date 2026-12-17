# Reproduction environment

This directory contains compact inputs, predictions, metrics, trained heads and
analysis scripts. Third-party Python package trees are excluded from submission.

The archived transformer bundle was built for CPython 3.11. Use Python 3.11
with that bundle. With another Python version, install compatible packages in
the active environment and the scripts will ignore the incompatible bundle.

- PyTorch 2.15.0 with the matching CUDA build
- transformers 4.46.3
- Chemprop 2.3.1
- RDKit 2026.03.6
- PoseBusters 0.6.5
- pandas, NumPy, SciPy, scikit-learn and joblib compatible with the saved models

The frozen ChemBERTa checkpoint and Ridge head remain in the submission because
their SHA-256 values are part of the saved results. The Chemprop checkpoint and
split manifest remain for the same reason.

For the original offline package bundles, set DHODH_LOCAL_RUNTIME to a
directory containing transformer_deps and posebusters_deps. On the current
machine set `DHODH_LOCAL_RUNTIME` to an explicit directory containing the optional package bundles. Without it, scripts use packages installed in the active environment and never search a parent folder.
A normal installed Python environment works without this variable. The bundle
does not include PyTorch, which remains a platform-specific installation. Set
RDKIT_DATA_DIR only if the active RDKit installation cannot locate its data.

Large logs and error records are retained as provenance. posebusters.pid was a
stale process marker and is archived with local runtime material.
