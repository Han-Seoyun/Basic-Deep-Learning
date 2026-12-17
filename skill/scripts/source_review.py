"""Offline claim provenance, target mapping and screening denominator checks."""
import argparse
import csv
import json
from pathlib import Path
from prepare_analysis import CITATIONS

EXP = Path(__file__).resolve().parents[2] / "experiment"
OUT = EXP / "source_review"


def read(path):
    return json.loads((EXP / path).read_bytes())


def rows(path):
    with (EXP / path).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def check(ok, label):
    if not ok:
        raise ValueError("Source or cohort mismatch: " + label)


def review():
    metadata = read("source_review/metadata.json")
    sources = metadata["sources"]
    links = set(CITATIONS.values())
    targets = []
    data = rows("target_comparison.csv")
    check(len(data) == len({r["target"] for r in data}) == 5, "target count")
    for row in data:
        gene, cid, pdb = (row[key] for key in ("target", "chembl_id", "pdb"))
        mapping = sources[cid]["record"]
        uid = mapping["accession"]
        protein = sources[uid]["record"]
        check(mapping["chembl_id"] == cid and protein["accession"] == uid and
              gene == protein["gene"] and mapping["taxon"] == protein["taxon"] == 9606, gene)
        structure = read(f"raw/pdb_{pdb}.json")
        url = "https://www.rcsb.org/structure/" + pdb
        check(structure["rcsb_id"] == pdb and url in links and
              structure["rcsb_entry_info"]["resolution_combined"] == [float(row["resolution"])], pdb)
        targets.append(dict(gene=gene, chembl=cid, uniprot=uid, pdb=pdb, resolution_A=float(row["resolution"]),
                            structure_doi=structure["rcsb_primary_citation"]["pdbx_database_id_DOI"],
                            structures=int(row["curated_unique_structures"]), scaffolds=int(row["murcko_scaffolds"])))
    chosen = read("target.json")
    lead, = [r for r in targets if r["gene"] == chosen["gene"]]
    check((lead["chembl"],lead["uniprot"],lead["pdb"]) ==
          (chosen["chembl_id"],chosen["uniprot"],chosen["pdb"]["id"]), "selected identity")
    check("https://doi.org/"+lead["structure_doi"] in links and sources["NCI"]["url"] in links, "clinical/structural")
    publications = {}
    for key, entry in sources.items():
        item = entry["record"]
        if "doi" not in item:
            continue
        if key.startswith("PMC"):
            check(item["pmcid"] == key,key)
            url = f"https://pmc.ncbi.nlm.nih.gov/articles/{key}/"
        elif key.isdigit():
            check(item["id"] == key,key)
            url = f"https://pubmed.ncbi.nlm.nih.gov/{key}/"
        else:
            check(item["doi"].lower() == key,key)
            url = "https://doi.org/"+item["doi"]
        check(url.lower() in {link.lower() for link in links} and item["title"], key)
        publications[key] = item["doi"]
    check(len(publications)==15, "publication count")
    status = read("raw/chembl_status.json")
    check(status["chembl_db_version"]=="ChEMBL_37" and status["disinct_compounds"]==2921148,"release")
    scores = rows("research_analysis/pareto_scenarios.csv")
    check(len(scores)==len({r["id"] for r in scores})==2507,"valid parent IDs")
    front = [r for r in scores if r["front_activity_docking_admet"]=="True"]
    lead_row, = [r for r in front if float(r["nearest_train_tanimoto"])>=.40]
    def count(group):
        return sum(float(r["best_CNNscore"])>float(lead_row["best_CNNscore"]) for r in group)
    check(len(front)==433 and lead_row["id"]=="CHEMBL4931814","prioritization")
    return dict(checked=metadata["checked"], targets=targets, publications=publications,
        cnnscore=dict(reference=lead_row["id"], all_valid=len(scores), higher_all=count(scores),
                      front=len(front), higher_front=count(front)),
        scopes=dict(AML="Sykes 2016 preclinical differentiation. JNJ-74856665 phase 1 only for that agent.",
                    structure="RCSB and Zeng for structure and ligand. UniProt for identity. PDB alone cannot establish clinical effects.",
                    local="ChEMBL 37 API snapshot for distinct_compounds. Local input rows and five-target curated counts are project calculations.",
                    threshold="Tanimoto 0.40 exploratory local rule. DataSAIL only for similarity checks."))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--verify",action="store_true")
    summary=review()
    dest=OUT/"summary.json"
    if parser.parse_args().verify:
        check(json.loads(dest.read_bytes())==summary,"source review")
    else:
        dest.write_bytes((json.dumps(summary,ensure_ascii=False,indent=2)+"\n").encode())
    print(len(summary["targets"]),len(summary["publications"]),summary["cnnscore"])
