"""Build the same compact, auditable course evidence for drafting, corrections and review."""
from pathlib import Path
import csv
import json

ROOT = Path(__file__).resolve().parents[2]
STUDIES = ("source_review", "selection_trace", "model_inventory", "ranking_study")
RESULTS = [f"experiment/{name}/summary.json" for name in STUDIES]
CHART = "experiment/ranking_study/holdout_enrichment.png"
INPUTS = RESULTS + ["experiment/selection_trace/candidate.json", "experiment/selection_trace/trace.csv",
                    "experiment/model_inventory/model_inventory.csv","experiment/source_review/metadata.json",
                    "experiment/ranking_study/enrichment_metrics.csv","experiment/ranking_study/test_rankings.csv"]
PACKET = "experiment/source_review/course_evidence.json"


def read(path):
    return json.loads((ROOT / path).read_bytes())


def compact():
    sources, trace, models, rank = map(read, RESULTS)
    candidate = read(INPUTS[4])
    if trace['candidate'] != candidate['id'] or candidate['id'] != sources['cnnscore']['reference']:
        raise ValueError("Candidate mismatch between independent course checks")
    with (ROOT/INPUTS[5]).open(encoding="utf-8-sig",newline="") as f:
        steps = list(csv.DictReader(f))
    if not trace['all_stages_conserve_counts'] or any(
            int(s["input"]) != sum(int(s[k]) for k in ("retained","failed","excluded")) for s in steps):
        raise ValueError("Unbalanced screening stage")
    with (ROOT/"experiment/raw/chembl_status.json").open() as f:
        release=json.load(f)
    study = {k:rank[k] for k in ("test_n","active_n","activity_definition","top_k_rule","tie_rule","bootstrap")}
    study["columns"] = ["top_percent","k","hits","EF","bootstrap_lo","bootstrap_hi","boundary_tie_crosses_cutoff"]
    study["models"] = {}
    for name, results in rank["models"].items():
        study["models"][name] = [[q, v["k"],v["hits"], round(v["EF"],3),
                                   *[round(x,3) for x in v["bootstrap_95pct"]],v["boundary_tie_crosses_cutoff"]]
                                  for q in (1,5,10) for v in [results[f"EF_{q}pct"]]]
    stability=rank["attentivefp_seed_top5_stability"]
    study.update(AttentiveFP_top5_mean_seed_Jaccard=round(stability["mean_pairwise_jaccard"],3),
                 shared_by_three_seeds=stability["all_three_consensus_n"],
                 baseline=1, ceiling_fixed_sample=round(rank["test_n"]/rank["active_n"],3),
                 scope="Post-hoc holdout analysis. Bootstrap prevalence varies. No model selection, superiority or prospective efficacy inference.")
    return dict(claim_scopes=sources["scopes"], targets=sources["targets"], CNNscore=sources["cnnscore"],
                ChEMBL37_snapshot=release["disinct_compounds"], candidate_trace=candidate,
                flow_columns=["stage","unit","input","retained","failed","excluded"],
                flow=[[s["stage"],s["unit"],*[int(s[k]) for k in ("input","retained","failed","excluded")]] for s in steps],
                exclusions=trace["exclusion_ledgers"], model_registry=[
                    [m["model"],m["training_target"],m["input"],m["output"],m["decision_role"],m["checkpoint"]["status"]]
                    for m in models["models"]], holdout_enrichment=study)


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--verify",action="store_true")
    data=compact()
    if parser.parse_args().verify:
        if read(PACKET)!=data:
            raise ValueError("Course evidence differs from source calculations")
    else:
        (ROOT/PACKET).write_bytes((json.dumps(data,indent=2,ensure_ascii=False)+"\n").encode())
    print("Course evidence:",len(data["flow"]), "stages,",len(data["model_registry"]),"models")
