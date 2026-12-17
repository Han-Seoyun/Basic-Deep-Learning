# Measured-activity docking controls

This experiment asks whether GNINA scores separate a small, deliberately balanced
held-out activity panel and records the candidate/reference interaction fingerprints.
It does not estimate prospective prevalence or experimental binding affinity.

The 40 controls are selected before docking from the locked scaffold test split. They
contain 20 unique-scaffold structures with measured pIC50 >= 7 and 20 unique-scaffold
structures with pIC50 < 6. The class extremes make this a stress test. Report the class
definition and sample size with AUROC.

From the folder containing `experiment/` and `skill/` run:

1. `python skill/scripts/experiment/docking_controls/run.py prepare`
2. `powershell -ExecutionPolicy Bypass -File skill/scripts/experiment/docking_controls/docker_gnina.ps1`
3. In an environment containing ProLIF 2.2.3, run
   `python skill/scripts/experiment/docking_controls/run.py analyze`. If the main environment lacks
   ProLIF, set `DHODH_PROLIF_PYTHON` to the executable of that environment first.

The pinned GNINA image, receptor hash, ligand hash, ETKDG seed and docking options are
stored in `metadata.json`. `summary.json` is the machine-readable result. `control_scores.csv`
links every measured control to its best-CNNscore pose. The candidate comparison includes
CHEMBL4931814, the model-choice alternative CHEMBL5952135 and crystal B5O. ProLIF uses
protein ATOM records only, so the interaction table excludes FMN and ORO contacts.

The three redocking SDFs and logs are frozen in `redocking_source/`. Analysis recomputes
the symmetry-corrected, in-place heavy-atom RMSD from those SDFs and links each row to
the SHA-256 of its corresponding log.

`docking_controls.png` is created from the saved CSVs by `python
skill/scripts/experiment/docking_controls/figure.py`. It uses Matplotlib at 300 dpi and places the
title above the plotting area. The displayed ProLIF contact counts are pose-dependent
descriptors and do not establish a binding mechanism.

`artifact_manifest.json` records the size and SHA-256 digest of every submitted file
in this experiment except Python bytecode caches and the manifest itself.
