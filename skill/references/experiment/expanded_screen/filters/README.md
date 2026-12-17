# Portable replay of the full property filter

The compact `filter_flags.csv.gz` has one row for each of 2,897,819 ChEMBL
inputs and 1,947 REINVENT inputs.  It stores source, original row ID, compound
ID and an unsigned 16-bit mask.  The bit definitions, original file sizes and
SHA-256 hashes are in `source_provenance.json`.

From the project root, replay every threshold and the connection to saved
activity predictions:

```powershell
python skill/scripts/replay_filters.py
```

Expected result:

- ChEMBL: 15 failed inputs, 892,046 physicochemical exclusions, 505,525
  solubility exclusions, 1,331,730 toxicity exclusions and 168,503 passes.
- REINVENT: 470 physicochemical exclusions, 244 solubility exclusions, 911
  toxicity exclusions and 322 passes.
- The pass IDs contain all 158,299 ChEMBL and 322 REINVENT structures with
  saved activity predictions.  The 10,204 intervening ChEMBL exclusions are
  the structure standardization/deduplication boundary.

The precedence is input failure, any missing required endpoint,
physicochemical rules, solubility, toxicity, then pass.  Multiple rule bits
remain available even though the summary reports only the first outcome.
PAINS is recorded by the source computation but was not a hard filter in this
expanded run.

To reconstruct the compact table from the original ADMET outputs, use the
included extractor.  It verifies the source hashes before extraction:

```powershell
python skill/scripts/experiment/expanded_screen/filters/extract_filter_flags.py `
  --chembl <full ChEMBL predictions.csv> `
  --reinvent <generated predictions.csv> `
  --config experiment/expanded_screen/filters/config.json `
  --output-dir experiment/expanded_screen/filters `
  --expected-chembl-sha256 e8241ad9724beb2efc0a42f015a9117be7a022f9d95ca3449627284fdf1cca28 `
  --expected-reinvent-sha256 625057ae57667d6ee241471f8358fb6e393f00269670bc161f69df48a9cdd7fb
```

This step reproduces filter decisions from saved ADMET predictions.  It does
not repeat ADMET neural inference.  The source hashes bind the compact table
to those upstream calculations.
