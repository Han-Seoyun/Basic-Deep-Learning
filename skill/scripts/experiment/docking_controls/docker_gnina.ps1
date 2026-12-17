$ErrorActionPreference = 'Stop'
$work = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../../../../experiment/docking_controls')).Path
$image = 'gnina/gnina@sha256:9da3dc61eef272cecb60798933a9a977d028c47024845fdf1f05a941ce5e25a2'
docker --context desktop-linux run --rm --gpus all `
  --mount "type=bind,source=$work,target=/work" `
  $image gnina --receptor /work/complex_H_review.pdb `
  --ligand /work/control_input.sdf --out /work/control_poses.sdf `
  --autobox_ligand /work/reference_B5O.sdf --autobox_add 4 `
  --seed 20261216 --exhaustiveness 8 --num_modes 3 --cnn_scoring rescore `
  2>&1 | Tee-Object -FilePath (Join-Path $work 'gnina.log')
if ($LASTEXITCODE -ne 0) { throw "GNINA failed with exit code $LASTEXITCODE" }
