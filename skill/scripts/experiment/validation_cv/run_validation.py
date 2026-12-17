"""Independent grouped validation and applicability-domain audit for DHODH models.

This script never edits the frozen training or screening evidence. It uses the
published model contract from experiment/models/gnn_config.json and writes only
next to this file.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import platform
import random
import sys
import time
from pathlib import Path

os.environ.setdefault("DGLBACKEND", "pytorch")

import dgl
import joblib
import numpy as np
import pandas as pd
import psutil
import rdkit
import sklearn
import torch
from dgllife.model import AttentiveFPPredictor
from dgllife.utils import (
    AttentiveFPAtomFeaturizer,
    AttentiveFPBondFeaturizer,
    smiles_to_bigraph,
)
from rdkit import Chem, DataStructs
from rdkit.Chem import rdFingerprintGenerator
from scipy.stats import spearmanr
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GroupKFold, GroupShuffleSplit
from torch.utils.data import DataLoader

HERE = (Path(__file__).resolve().parents[4] / "experiment" / "validation_cv")
EXPERIMENT = HERE.parent
TRAINING = EXPERIMENT / "training"
SEED = 20261216
MODEL_SEEDS = [17, 29, 43]
N_FOLDS = 5
ATOM = AttentiveFPAtomFeaturizer()
BOND = AttentiveFPBondFeaturizer()
FPGEN = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048)
torch.set_num_threads(2)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def graph(smiles: str):
    return smiles_to_bigraph(
        smiles, node_featurizer=ATOM, edge_featurizer=BOND, add_self_loop=False
    )


def model() -> AttentiveFPPredictor:
    return AttentiveFPPredictor(
        node_feat_size=ATOM.feat_size(), edge_feat_size=BOND.feat_size(),
        num_layers=2, num_timesteps=2, graph_feat_size=64, n_tasks=1,
        dropout=0.15,
    )


def collate(rows):
    graphs, values = zip(*rows)
    return dgl.batch(graphs), torch.tensor(values, dtype=torch.float32)


def predict_gnn(network, graphs):
    network.eval()
    output = []
    with torch.no_grad():
        for start in range(0, len(graphs), 64):
            batch = dgl.batch(graphs[start:start + 64])
            output.extend(
                network(batch, batch.ndata["h"], batch.edata["e"])
                .flatten().tolist()
            )
    return np.asarray(output)


def metric_row(y, pred):
    y = np.asarray(y)
    pred = np.asarray(pred)
    active = y >= 6
    called = pred >= 6
    result = {
        "n": int(len(y)),
        "MAE": float(mean_absolute_error(y, pred)),
        "RMSE": float(np.sqrt(mean_squared_error(y, pred))),
        "R2": float(r2_score(y, pred)),
        "Spearman": float(spearmanr(y, pred).statistic),
        "AUROC_pIC50_ge_6": float(roc_auc_score(active, pred)),
        "precision_pIC50_ge_6": float(precision_score(active, called, zero_division=0)),
        "recall_pIC50_ge_6": float(recall_score(active, called, zero_division=0)),
    }
    return result


def assay_components(series: pd.Series) -> pd.Series:
    parent = {}

    def find(item):
        parent.setdefault(item, item)
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    def union(left, right):
        left, right = find(left), find(right)
        if left != right:
            parent[max(left, right)] = min(left, right)

    parsed = series.str.split(";")
    for values in parsed:
        for value in values[1:]:
            union(values[0], value)
    return parsed.map(lambda values: find(sorted(find(value) for value in values)[0]))


def nearest_similarity(fingerprints, train_index, query_index):
    train = [fingerprints[i] for i in train_index]
    values = []
    for index in query_index:
        values.append(max(DataStructs.BulkTanimotoSimilarity(fingerprints[index], train)))
    return np.asarray(values)


def fit_fold(df, graphs, bits, fingerprints, groups, mode, fold, train_idx, test_idx):
    inner_train_pos, inner_val_pos = next(
        GroupShuffleSplit(n_splits=1, test_size=0.15, random_state=SEED + fold)
        .split(train_idx, groups=groups.iloc[train_idx])
    )
    inner_train = train_idx[inner_train_pos]
    inner_val = train_idx[inner_val_pos]
    assert not set(groups.iloc[inner_train]) & set(groups.iloc[inner_val])
    assert not set(groups.iloc[train_idx]) & set(groups.iloc[test_idx])

    y = df.pIC50.to_numpy()
    mean = float(y[inner_train].mean())
    sd = float(y[inner_train].std())
    scaled = (y - mean) / sd
    predictions = []
    histories = []
    seed_details = []
    started = time.perf_counter()

    for seed in MODEL_SEEDS:
        torch.manual_seed(seed)
        np.random.seed(seed)
        random.seed(seed)
        dgl.seed(seed)
        network = model()
        optimizer = torch.optim.Adam(
            network.parameters(), lr=0.001, weight_decay=1e-5
        )
        loader = DataLoader(
            [(graphs[i], scaled[i]) for i in inner_train], batch_size=64,
            shuffle=True, collate_fn=collate,
        )
        best = float("inf")
        best_state = None
        best_epoch = None
        bad = 0
        for epoch in range(1, 61):
            network.train()
            losses = []
            for batch, target in loader:
                optimizer.zero_grad()
                pred = network(batch, batch.ndata["h"], batch.edata["e"]).flatten()
                loss = torch.nn.functional.mse_loss(pred, target)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(network.parameters(), 5)
                optimizer.step()
                losses.append(float(loss.item()))
            val_pred = predict_gnn(network, [graphs[i] for i in inner_val]) * sd + mean
            val_rmse = float(np.sqrt(mean_squared_error(y[inner_val], val_pred)))
            histories.append({
                "validation_mode": mode, "outer_fold": fold, "seed": seed,
                "epoch": epoch, "train_scaled_MSE": float(np.mean(losses)),
                "inner_validation_RMSE": val_rmse,
            })
            if val_rmse < best - 1e-4:
                best = val_rmse
                best_state = copy.deepcopy(network.state_dict())
                best_epoch = epoch
                bad = 0
            else:
                bad += 1
            if bad >= 10:
                break
        network.load_state_dict(best_state)
        checkpoint_dir = HERE / "checkpoints"
        checkpoint_dir.mkdir(exist_ok=True)
        checkpoint_path = checkpoint_dir / f"{mode}_fold{fold}_seed{seed}.pt"
        torch.save({
            "state_dict": best_state, "validation_mode": mode,
            "outer_fold": fold, "seed": seed, "best_epoch": best_epoch,
            "inner_validation_RMSE": best, "label_mean": mean,
            "label_sd": sd, "inner_training_chembl_ids":
            df.iloc[inner_train].chembl_id.tolist(),
        }, checkpoint_path)
        predictions.append(
            predict_gnn(network, [graphs[i] for i in test_idx]) * sd + mean
        )
        seed_details.append({
            "seed": seed, "best_epoch": best_epoch,
            "inner_validation_RMSE": best,
            "checkpoint": checkpoint_path.relative_to(EXPERIMENT).as_posix(),
        })

    forest_started = time.perf_counter()
    forest = ExtraTreesRegressor(
        n_estimators=300, min_samples_leaf=2, max_features=0.5,
        random_state=17, n_jobs=1,
    )
    forest.fit(bits[inner_train], y[inner_train])
    forest_pred = forest.predict(bits[test_idx])
    forest_seconds = time.perf_counter() - forest_started
    gnn_pred = np.mean(predictions, axis=0)
    similarity = nearest_similarity(fingerprints, inner_train, test_idx)
    elapsed = time.perf_counter() - started

    rows = df.iloc[test_idx][
        ["chembl_id", "canonical_smiles", "scaffold", "pIC50", "assay_ids"]
    ].copy()
    rows.insert(0, "validation_mode", mode)
    rows.insert(1, "outer_fold", fold)
    rows["inner_training_n"] = len(inner_train)
    rows["inner_validation_n"] = len(inner_val)
    rows["nearest_inner_train_tanimoto"] = similarity
    for seed, pred in zip(MODEL_SEEDS, predictions):
        rows[f"attentivefp_seed{seed}"] = pred
    rows["attentivefp_mean"] = gnn_pred
    rows["attentivefp_seed_sd"] = np.std(predictions, axis=0)
    rows["extratrees"] = forest_pred
    rows["attentivefp_abs_error"] = np.abs(rows.pIC50 - gnn_pred)
    rows["extratrees_abs_error"] = np.abs(rows.pIC50 - forest_pred)

    metrics = []
    for name, pred in [("AttentiveFP ensemble", gnn_pred), ("ECFP ExtraTrees", forest_pred)]:
        record = {
            "validation_mode": mode, "outer_fold": fold, "model": name,
            "outer_test_n": len(test_idx), "outer_test_groups": int(groups.iloc[test_idx].nunique()),
            "inner_training_n": len(inner_train), "inner_validation_n": len(inner_val),
            **metric_row(y[test_idx], pred),
        }
        metrics.append(record)
    detail = {
        "validation_mode": mode, "outer_fold": fold,
        "outer_training_n": len(train_idx), "outer_test_n": len(test_idx),
        "inner_training_n": len(inner_train), "inner_validation_n": len(inner_val),
        "outer_test_groups": int(groups.iloc[test_idx].nunique()),
        "attentivefp_seed_selection": seed_details,
        "elapsed_seconds_all_models": elapsed,
        "extratrees_fit_predict_seconds": forest_seconds,
    }
    print(mode, "fold", fold, "seconds", round(elapsed, 1), flush=True)
    return rows, metrics, histories, detail


def finite_sample_quantile(values, coverage=0.9):
    values = np.sort(np.asarray(values))
    rank = min(len(values), int(np.ceil((len(values) + 1) * coverage)))
    return float(values[rank - 1])


def build_applicability(scaffold_oof, official_test, candidates):
    bins = [-0.001, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 1.001]
    labels = ["<0.30", "0.30–<0.40", "0.40–<0.50", "0.50–<0.60", "0.60–<0.70", "0.70–<0.80", "≥0.80"]
    scaffold_oof["similarity_bin"] = pd.cut(
        scaffold_oof.nearest_inner_train_tanimoto, bins=bins, labels=labels,
        right=False,
    )
    rows = []
    quantiles = {}
    for model_name, pred_col, error_col in [
        ("AttentiveFP ensemble", "attentivefp_mean", "attentivefp_abs_error"),
        ("ECFP ExtraTrees", "extratrees", "extratrees_abs_error"),
    ]:
        global_q = finite_sample_quantile(scaffold_oof[error_col], 0.9)
        quantiles[model_name] = {"global_q90": global_q, "bins": {}}
        for label in labels:
            group = scaffold_oof[scaffold_oof.similarity_bin == label]
            if group.empty:
                continue
            local_q = finite_sample_quantile(group[error_col], 0.9)
            quantiles[model_name]["bins"][label] = {
                "n": len(group), "q90": local_q,
            }
            rows.append({
                "model": model_name, "similarity_bin": label, "n": len(group),
                **metric_row(group.pIC50, group[pred_col]),
                "absolute_error_q90": local_q,
                "uses_global_q90_for_candidates": len(group) < 30,
            })

        test_pred = official_test[
            "gnn_mean" if model_name.startswith("Attentive") else "ecfp_extratrees"
        ]
        coverage = np.mean(np.abs(official_test.pIC50 - test_pred) <= global_q)
        quantiles[model_name]["official_test_global_q90_coverage"] = float(coverage)

    p05 = float(scaffold_oof.nearest_inner_train_tanimoto.quantile(0.05))
    p25 = float(scaffold_oof.nearest_inner_train_tanimoto.quantile(0.25))
    candidates["support_category"] = np.select(
        [candidates.nearest_train_tanimoto < p05, candidates.nearest_train_tanimoto < p25],
        ["low_support", "limited_support"], default="higher_support",
    )
    candidates["similarity_bin"] = pd.cut(
        candidates.nearest_train_tanimoto, bins=bins, labels=labels, right=False,
    ).astype(str)
    for name, pred_col, prefix in [
        ("AttentiveFP ensemble", "gnn_pIC50_mean", "attentivefp"),
        ("ECFP ExtraTrees", "ecfp_extratrees_pIC50", "extratrees"),
    ]:
        q = quantiles[name]["global_q90"]
        candidates[f"{prefix}_global_q90"] = q
        candidates[f"{prefix}_lower90"] = candidates[pred_col] - q
        candidates[f"{prefix}_upper90"] = candidates[pred_col] + q
        candidates[f"{prefix}_local_or_global_q90"] = [
            quantiles[name]["bins"].get(label, {}).get("q90", q)
            if quantiles[name]["bins"].get(label, {}).get("n", 0) >= 30 else q
            for label in candidates.similarity_bin
        ]
    return pd.DataFrame(rows), candidates, quantiles, {"similarity_p05": p05, "similarity_p25": p25}


def main():
    started = time.time()
    part_count = int(os.environ.get("CV_PART_COUNT", "1"))
    part_index = int(os.environ.get("CV_PART_INDEX", "0"))
    if not 0 <= part_index < part_count:
        raise ValueError("CV_PART_INDEX must be within CV_PART_COUNT")
    source = TRAINING / "DHODH_split.csv"
    df = pd.read_csv(source)
    original = df.copy(deep=True)
    development = df[df.split.isin(["train", "validation"])].reset_index(drop=True)
    official_test = pd.read_csv(
        EXPERIMENT / "research_analysis" / "test_similarity_error_diagnostics.csv"
    )
    expected_test = df[df.split == "test"]["chembl_id"].tolist()
    assert set(official_test.chembl_id) == set(expected_test)
    development["assay_component"] = assay_components(development.assay_ids)
    graphs = [graph(value) for value in development.canonical_smiles]
    mols = [Chem.MolFromSmiles(value) for value in development.canonical_smiles]
    fingerprints = [FPGEN.GetFingerprint(mol) for mol in mols]
    bits = np.stack([FPGEN.GetFingerprintAsNumPy(mol) for mol in mols])

    all_predictions, all_metrics, all_history, details, assignments = [], [], [], [], []
    task_number = 0
    for mode, groups in [
        ("scaffold_5fold", development.scaffold),
        ("assay_component_5fold", development.assay_component),
    ]:
        splitter = GroupKFold(n_splits=N_FOLDS, shuffle=True, random_state=SEED)
        for fold, (train_idx, test_idx) in enumerate(
            splitter.split(development, groups=groups), start=1
        ):
            selected = task_number % part_count == part_index
            task_number += 1
            if not selected:
                continue
            for idx in test_idx:
                assignments.append({
                    "validation_mode": mode, "outer_fold": fold,
                    "chembl_id": development.iloc[idx].chembl_id,
                    "group": groups.iloc[idx],
                })
            prediction, metrics, history, detail = fit_fold(
                development, graphs, bits, fingerprints, groups, mode, fold,
                train_idx, test_idx,
            )
            all_predictions.append(prediction)
            all_metrics.extend(metrics)
            all_history.extend(history)
            details.append(detail)

    prediction_df = pd.concat(all_predictions, ignore_index=True)
    metric_df = pd.DataFrame(all_metrics)
    assignment_df = pd.DataFrame(assignments)
    history_df = pd.DataFrame(all_history)
    assert original.equals(pd.read_csv(source))

    if part_count > 1:
        parts = HERE / "parts"
        parts.mkdir(exist_ok=True)
        prefix = parts / f"part{part_index}"
        assignment_df.to_csv(str(prefix) + "_assignments.csv", index=False, encoding="utf-8-sig")
        prediction_df.to_csv(str(prefix) + "_predictions.csv", index=False, encoding="utf-8-sig")
        metric_df.to_csv(str(prefix) + "_metrics.csv", index=False, encoding="utf-8-sig")
        history_df.to_csv(str(prefix) + "_history.csv", index=False, encoding="utf-8-sig")
        Path(str(prefix) + "_details.json").write_text(
            json.dumps({"part_index": part_index, "part_count": part_count,
                        "details": details, "elapsed_seconds": time.time() - started}, indent=2),
            encoding="utf-8",
        )
        print("PART_COMPLETE", part_index, "tasks", len(details), flush=True)
        return

    assert prediction_df.groupby("validation_mode").chembl_id.nunique().eq(len(development)).all()

    scaffold_oof = prediction_df[prediction_df.validation_mode == "scaffold_5fold"].copy()
    pareto = pd.read_csv(EXPERIMENT / "research_analysis" / "pareto_scenarios.csv")
    analogues = pd.read_csv(EXPERIMENT / "analogue_evaluation" / "analogue_results.csv")
    candidates = pd.concat([
        pareto[pareto.id.isin(["CHEMBL4931814", "CHEMBL5952135"])][
            ["id", "gnn_pIC50_mean", "ecfp_extratrees_pIC50", "nearest_train_tanimoto"]
        ].assign(candidate_set="parent_comparison"),
        analogues[analogues.exploratory_hit][
            ["id", "gnn_pIC50_mean", "ecfp_extratrees_pIC50", "nearest_train_tanimoto"]
        ].assign(candidate_set="mol2mol_exploratory"),
    ], ignore_index=True)
    applicability, candidates, quantiles, thresholds = build_applicability(
        scaffold_oof, official_test, candidates
    )

    aggregate = []
    for mode in prediction_df.validation_mode.unique():
        group = prediction_df[prediction_df.validation_mode == mode]
        for name, column in [("AttentiveFP ensemble", "attentivefp_mean"), ("ECFP ExtraTrees", "extratrees")]:
            aggregate.append({"validation_mode": mode, "model": name, **metric_row(group.pIC50, group[column])})

    assignment_df.to_csv(HERE / "fold_assignments.csv", index=False, encoding="utf-8-sig")
    prediction_df.to_csv(HERE / "oof_predictions.csv", index=False, encoding="utf-8-sig")
    metric_df.to_csv(HERE / "fold_metrics.csv", index=False, encoding="utf-8-sig")
    history_df.to_csv(HERE / "learning_curves.csv", index=False, encoding="utf-8-sig")
    applicability.to_csv(HERE / "applicability_by_similarity.csv", index=False, encoding="utf-8-sig")
    candidates.to_csv(HERE / "candidate_uncertainty.csv", index=False, encoding="utf-8-sig")

    metadata = {
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "command": "python skill/scripts/experiment/validation_cv/run_validation.py",
        "source": "experiment/training/DHODH_split.csv",
        "source_sha256": sha256(source),
        "source_unchanged_after_run": original.equals(pd.read_csv(source)),
        "development_scope": "original train + validation only; original test excluded from all CV fitting and checkpoint selection",
        "official_test_role": "coverage audit using frozen original predictions only",
        "python": sys.version, "platform": platform.platform(),
        "packages": {
            "torch": torch.__version__, "dgl": dgl.__version__,
            "dgllife": __import__("dgllife").__version__, "rdkit": rdkit.__version__,
            "numpy": np.__version__, "pandas": pd.__version__,
            "scikit-learn": sklearn.__version__,
        },
        "hardware": {
            "processor": platform.processor(), "logical_cpu": psutil.cpu_count(),
            "memory_bytes": psutil.virtual_memory().total,
            "torch_threads": torch.get_num_threads(), "device": "cpu",
        },
        "model_contract": {
            "architecture": "DGL-LifeSci AttentiveFPPredictor",
            "num_layers": 2, "num_timesteps": 2, "graph_feat_size": 64,
            "dropout": 0.15, "seeds": MODEL_SEEDS, "batch_size": 64,
            "max_epochs": 60, "patience": 10,
            "baseline": "Morgan radius 2, 2048-bit ECFP + ExtraTrees 300 trees, min_samples_leaf 2, max_features 0.5, one job to avoid Windows worker-spawn overhead",
        },
        "fold_details": details,
        "checkpoint_sha256": {
            path.relative_to(EXPERIMENT).as_posix(): sha256(path)
            for path in sorted((HERE / "checkpoints").glob("*.pt"))
        },
        "elapsed_seconds": time.time() - started,
    }
    summary = {
        "development_n": len(development), "official_test_n": len(official_test),
        "development_scaffolds": int(development.scaffold.nunique()),
        "development_assay_components": int(development.assay_component.nunique()),
        "aggregate_metrics": aggregate,
        "conformal_90": quantiles, "support_thresholds_from_scaffold_oof": thresholds,
        "interpretation": [
            "Outer-fold predictions are untouched by fitting and checkpoint selection.",
            "Inner validation is group-disjoint and selects AttentiveFP checkpoints; both models fit the same inner-training rows.",
            "Assay components join assays connected through multi-assay molecules, preventing an assay bridge across folds.",
            "The 90% intervals are finite-sample absolute-residual intervals calibrated on scaffold OOF predictions; they quantify empirical model error, not experimental or clinical uncertainty.",
            "Similarity categories are empirical support strata based on OOF quantiles, not validated applicability-domain boundaries.",
        ],
    }
    (HERE / "run_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    (HERE / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    for filename in [
        "fold_assignments.csv", "oof_predictions.csv", "fold_metrics.csv",
        "learning_curves.csv", "applicability_by_similarity.csv",
        "candidate_uncertainty.csv", "run_metadata.json", "summary.json",
    ]:
        print(filename, sha256(HERE / filename), flush=True)


if __name__ == "__main__":
    main()
