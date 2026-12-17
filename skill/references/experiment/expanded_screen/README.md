# Portable replay of the expanded DHODH screen

This directory makes the latest selection reproducible from compact saved
predictions.  It removes the report's dependency on the former top-level
`predock_20261123/` directory.  Run from the project root:

```powershell
python skill/scripts/replay_screen.py
```

The command is offline and inference-free.  It reads only `inputs/` and
`expected/` below this directory, then replaces `outputs/` deterministically.
It fails if IDs, row counts, state coverage, parent aggregation, Pareto flags,
the final priority, or representative-pose coverage differ.

## Replayed decisions

1. Start with 158,621 structures carrying saved AttentiveFP, ECFP ExtraTrees,
   ADMET and similarity predictions.
2. Apply the recorded pIC50 minimum and model-gap rules, then the deterministic
   scaffold-pair ordering.  The first 5,000 slots contain 2,596 eligible
   structures because the eligible pool is smaller than the requested cap.
3. Confirm that the 2,509 parents surviving structure preparation are an
   order-preserving subset of this selection.  The verified parent/state CSVs
   are frozen outputs of tautomer, protomer, stereochemistry and 3D geometry
   preparation.
4. Join all 3,879 verified states to the complete GNINA state-score table.
   Remove the six recorded invalid states, choose each parent's highest
   CNNscore state and retain 2,507 parents.
5. Recompute four Pareto fronts and the exploratory similarity/model-agreement
   context.  The unique full-combination priority must be CHEMBL4931814.
6. Verify that all 2,507 retained representatives have PoseBusters records and
   count the 2,208 representatives passing all 22 recorded checks.

## Directory contract

- `inputs/scored_predictions.csv.gz` contains only columns used downstream of
  neural inference.  Its source and transformation are recorded in
  `source_provenance.json`.
- `inputs/verified_*.csv` and `inputs/state_scores.csv` are portable copies
  of the structure-preparation and GNINA handoffs.
- `expected/` contains the previously published parent aggregation and
  Pareto result for regression comparison.
- `outputs/replay_summary.json` is the compact report evidence.
- `outputs/replay_manifest.json` records all portable input and output hashes.

## Reproducibility boundary

This replay begins with saved predictions.  It does not rerun the 5.7 GB
ChEMBL ADMET inference, neural models, RDKit 3D preparation, GNINA docking or
PoseBusters.  Those are expensive upstream computations with their own model,
configuration and hash evidence.  This directory independently reproduces
every deterministic decision from those saved predictions through the final
priority.  GNINA and PoseBusters outputs remain computational diagnostics.
The similarity threshold 0.40 and model-gap threshold 1.5 pIC50 are exploratory
heuristics rather than validated applicability-domain boundaries.

