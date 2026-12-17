"""Build and verify the model, checkpoint, and resource inventory.

This script reads only submitted experiment artifacts. It does not load models
or claim that an absent third-party checkpoint is independently executable.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "experiment/model_inventory"


def read(relative: str):
    return json.loads((ROOT / relative).read_bytes())


def sha(relative: str) -> str:
    h = hashlib.sha256()
    with (ROOT / relative).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def evidence(relative: str) -> dict:
    path = ROOT / relative
    return {"path": relative, "bytes": path.stat().st_size, "sha256": sha(relative)}


def build() -> dict:
    benchmark = read("experiment/benchmark/summary.json")
    bench = {(x["model"], x["device"]): x for x in benchmark["models"]}
    gnn = read("experiment/models/gnn_config.json")
    chemberta = read("experiment/research_analysis/chemberta_metrics.json")
    chemprop = read("experiment/research_analysis/chemprop_metrics.json")
    admet = read("experiment/admet/run_metadata.json")
    initial_gen = read("experiment/generated/generation_plan.json")
    mol2mol = read("experiment/generated/seeded/environment.json")
    docking = read("experiment/docking_controls/metadata.json")

    def resources(name: str):
        rows = []
        for device in ("cpu", "cuda"):
            item = bench.get((name, device))
            if item:
                rows.append({
                    "device": device,
                    "n": item["n"],
                    "median_inference_seconds": item["inference_median_seconds"],
                    "molecules_per_second": item["throughput_median_molecules_per_second"],
                    "peak_rss_mib": item["peak_rss_mib"],
                    "peak_cuda_allocated_mib": item["peak_cuda_allocated_mib"],
                    "measurement_scope": "same frozen 253-compound scaffold-held-out test set; one warm-up and three full repetitions",
                })
        return rows

    attentive_files = [evidence(f"experiment/models/attentivefp_seed{s}.pt") for s in gnn["seeds"]]
    models = [
        {
            "model": "AttentiveFP ensemble",
            "class": "deep-learning activity regressor",
            "training_target": "curated human DHODH exact biochemical IC50 transformed to pIC50",
            "input": "canonical isomeric SMILES converted to molecular graphs",
            "output": "mean pIC50 prediction from seeds 17, 29, and 43",
            "decision_role": "primary activity gate and final-candidate activity estimate",
            "software": {"architecture": gnn["architecture"], "dgl": "1.1.2", "dgllife": "0.3.2", "method_source": "https://pubmed.ncbi.nlm.nih.gov/31408336/"},
            "checkpoint": {"status": "included", "files": attentive_files},
            "resources": resources("AttentiveFP ensemble (3 seeds)"),
            "limits": ["Three seeds share one scaffold split and are not independent external validation."],
        },
        {
            "model": "ECFP ExtraTrees",
            "class": "fingerprint machine-learning activity baseline",
            "training_target": "same curated human DHODH pIC50 split as AttentiveFP",
            "input": "Morgan ECFP fingerprint",
            "output": "predicted pIC50",
            "decision_role": "independent representation gate and disagreement check",
            "software": {"scikit-learn": "1.9.1", "method_source": "https://doi.org/10.1007/s10994-006-6226-1"},
            "checkpoint": {"status": "included", "files": [evidence("experiment/models/ecfp_extratrees.joblib")]},
            "resources": resources("ECFP ExtraTrees"),
            "limits": ["The saved scikit-learn estimator has no CUDA inference path."],
        },
        {
            "model": "Frozen ChemBERTa + Ridge",
            "class": "SMILES-transformer comparison regressor",
            "training_target": "frozen pretrained encoder; Ridge head fitted to project DHODH pIC50 training split",
            "input": "tokenized SMILES",
            "output": "Ridge pIC50 prediction from attention-masked mean-pooled embeddings",
            "decision_role": "held-out model comparison and candidate sensitivity analysis; not a screening gate",
            "software": {"checkpoint_name": chemberta["model"], "transformers": chemberta["transformers"], "torch": chemberta["torch"], "method_source": "https://arxiv.org/abs/2010.09885"},
            "checkpoint": {"status": "included", "files": [evidence("experiment/research_analysis/chemberta_model/pytorch_model.bin"), evidence("experiment/research_analysis/chemberta_ridge.joblib")]},
            "resources": resources("Frozen ChemBERTa + Ridge"),
            "limits": ["The encoder is frozen; only the Ridge head was fitted to this project."],
        },
        {
            "model": "Chemprop D-MPNN",
            "class": "directed-message-passing comparison regressor",
            "training_target": "project DHODH pIC50 training split; validation-only early stopping",
            "input": "canonical SMILES converted to directed molecular graphs",
            "output": "predicted pIC50",
            "decision_role": "held-out model comparison; not a screening gate",
            "software": {"chemprop": "2.3.1", "implementation_source": "https://github.com/chemprop/chemprop"},
            "checkpoint": {"status": "included", "files": [evidence("experiment/research_analysis/chemprop_run/model_0/best.pt")]},
            "resources": resources("Chemprop D-MPNN"),
            "limits": [chemprop["note"]],
        },
        {
            "model": "ADMET-AI",
            "class": "pretrained ADMET and physicochemical predictor",
            "training_target": "official ADMET-AI endpoint models; no project retraining",
            "input": "RDKit canonical isomeric SMILES",
            "output": "endpoint-specific regression values or class probabilities",
            "decision_role": "full-library solubility, physicochemical, and ADMET filtering",
            "software": {"admet_ai": admet["packages"]["admet_ai"], "chemprop": admet["packages"]["chemprop"], "torch": admet["packages"]["torch"], "official_source": admet["official_source"]},
            "checkpoint": {"status": "recorded_external_not_submitted", "official_source": admet["official_source"], "recorded_weight_hashes": [x["sha256"] for x in admet["weights"]]},
            "resources": [{"device": admet["device"], "n": admet["rows_done"], "compute_seconds": admet["compute_seconds"], "rows_per_second": admet["rows_per_second"], "measurement_scope": "complete ChEMBL input run; not comparable to the 253-compound benchmark"}],
            "limits": ["Weights are not in the submitted experiment folder; exact hashes are recorded and predictions are submitted.", "Endpoint direction must be read from endpoint metadata."],
        },
        {
            "model": "GNINA",
            "class": "3D CNN docking and pose scorer",
            "training_target": "pretrained GNINA container models; no project retraining",
            "input": "prepared receptor, docking box, and protonated 3D ligand states",
            "output": "pose, CNNscore, CNNaffinity, and minimizedAffinity",
            "decision_role": "structure-based score and pose evaluation",
            "software": {"container_digest": docking["gnina_image"], "method_source": "https://doi.org/10.1186/s13321-021-00522-2"},
            "checkpoint": {"status": "container_digest_recorded", "container": docking["gnina_image"]},
            "resources": [],
            "limits": ["No model-weight file is submitted separately; the immutable container digest is the execution identity.", "Docking scores are model outputs rather than experimental binding affinities."],
        },
        {
            "model": "REINVENT4",
            "class": "SMILES generative model",
            "training_target": "pretrained PubChem prior for initial sampling and pretrained Mol2Mol prior for candidate-conditioned sampling; no project fine-tuning",
            "input": "initial prior sampling or CHEMBL4931814-conditioned Mol2Mol input",
            "output": "generated SMILES subsequently validated and rescored by separate tools",
            "decision_role": "chemical-space expansion",
            "software": {"initial_version": "4.8.24", "mol2mol_version": mol2mol["reinvent"], "method_source": "https://doi.org/10.1186/s13321-024-00812-5"},
            "checkpoint": {"status": "initial_included_mol2mol_recorded_external", "initial": evidence("experiment/models/reinvent_pubchem.prior"), "initial_expected_sha256": initial_gen["prior_sha256"], "mol2mol_sha256": mol2mol["sha256"], "mol2mol_url": mol2mol["url"]},
            "resources": [],
            "limits": ["Generation probability and QED are not DHODH activity measurements.", "The Mol2Mol prior hash and URL are recorded but its weight file is not submitted."],
        },
    ]
    sources = [
        evidence("experiment/models/gnn_config.json"),
        evidence("experiment/benchmark/summary.json"),
        evidence("experiment/admet/run_metadata.json"),
        evidence("experiment/docking_controls/metadata.json"),
        evidence("experiment/generated/generation_plan.json"),
        evidence("experiment/generated/seeded/environment.json"),
        evidence("experiment/research_analysis/chemberta_metrics.json"),
        evidence("experiment/research_analysis/chemprop_metrics.json"),
    ]
    return {
        "schema_version": 1,
        "scope": "Models that produced project predictions or direct comparison results",
        "models": models,
        "source_evidence": sources,
        "interpretation": {
            "selection": "AttentiveFP and ExtraTrees are the activity gates; ChemBERTa and Chemprop are held-out comparison models.",
            "resource_scope": "Only the four frozen activity models share the matched 253-compound benchmark. Other timings have different inputs and must not be compared as model speed rankings.",
            "reproduction": "Included checkpoints can be hash-verified directly. External ADMET-AI and Mol2Mol weights require official retrieval followed by recorded-hash verification; GNINA is pinned by container digest.",
        },
    }


def csv_rows(data: dict):
    for model in data["models"]:
        resources = model["resources"] or [{}]
        for item in resources:
            yield {
                "model": model["model"], "class": model["class"], "training_target": model["training_target"],
                "input": model["input"], "output": model["output"], "decision_role": model["decision_role"],
                "checkpoint_status": model["checkpoint"]["status"], "device": item.get("device", "not_measured"),
                "n": item.get("n", ""), "median_inference_seconds": item.get("median_inference_seconds", ""),
                "molecules_per_second": item.get("molecules_per_second", ""), "peak_rss_mib": item.get("peak_rss_mib", ""),
                "peak_cuda_allocated_mib": item.get("peak_cuda_allocated_mib", ""),
            }


def render(data: dict) -> tuple[bytes, bytes]:
    summary = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()
    import io
    stream = io.StringIO(newline="")
    fields = list(next(iter(csv_rows(data))).keys())
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
    writer.writeheader(); writer.writerows(csv_rows(data))
    return summary, stream.getvalue().encode("utf-8-sig")


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args(argv)
    data = build(); summary, table = render(data)
    if args.verify:
        if (OUT / "summary.json").read_bytes() != summary or (OUT / "model_inventory.csv").read_bytes() != table:
            raise SystemExit("model inventory differs from submitted source evidence")
        print(json.dumps({"verified": True, "models": len(data["models"]), "included_or_pinned": 7,
                          "matched_benchmark_models": 4}, ensure_ascii=False))
        return
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_bytes(summary)
    (OUT / "model_inventory.csv").write_bytes(table)
    print(OUT)


if __name__ == "__main__":
    main()
