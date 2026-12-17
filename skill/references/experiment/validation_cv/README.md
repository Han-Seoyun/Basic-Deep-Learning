# Grouped validation and applicability-domain audit

This directory contains newly fitted validation models. It does not replace the
frozen original split or the screening models.

`run_validation.py` uses only the original `train` and `validation` rows for
five-fold scaffold and assay-component validation. The original `test` rows are
never used for fitting or checkpoint selection. Their frozen predictions are
used only to audit empirical interval coverage.

The AttentiveFP architecture and optimizer match
`experiment/models/gnn_config.json`. Each outer fold has a group-disjoint inner
validation set. Seeds 17, 29 and 43 select checkpoints independently. ExtraTrees
uses the same inner-training rows as AttentiveFP. The assay-component split joins
assays connected by a molecule measured in multiple assays, preventing those
bridges from crossing folds.

Run from the submission root with Python 3.11 and the versions in
`requirements.lock.txt`:

```
python skill/scripts/experiment/validation_cv/run_validation.py
```

The recorded run used three independent workers. Set `CV_PART_COUNT=3` and
`CV_PART_INDEX` to 0, 1, and 2 for the workers, then execute
`merge_validation.py`. Each fold and seed checkpoint records its training IDs,
label scaling, selected epoch, and inner-validation RMSE.

Run `python skill/scripts/experiment/validation_cv/verify.py` after merging. It validates the
frozen source hash, all artifact hashes, group isolation, OOF coverage, 30
checkpoints, and the candidate uncertainty table.

The script writes fold assignments, outer-fold predictions, fold metrics,
learning curves, similarity-stratified errors, candidate uncertainty intervals,
`summary.json`, and `run_metadata.json`. The 90% intervals use finite-sample
absolute residual quantiles from scaffold out-of-fold predictions. They describe
empirical prediction error and do not establish experimental or clinical
uncertainty. Similarity support categories are empirical strata rather than a
validated applicability-domain cutoff.
