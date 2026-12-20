"""Describe only the current execution and its delivered exhibits. Never edit a manuscript."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys

SOURCE_MAP = "experiment/selection_trace/course_sources.json"

from runpy import run_path
conclusion_index = run_path(str(Path(__file__).parent / "deep/structure.py"))["conclusion_index"]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def host():
    """Record only opt-in public launch metadata. No environment dump or command line."""
    label = os.environ.get("DHODH_HOST", "")
    version = os.environ.get("DHODH_HOST_VERSION", "")
    result = dict(python=sys.version.split()[0], host="unspecified")
    if label in {"Oh-My-Codex", "Codex", "OpenCode", "Python"}:
        result["host"] = label
        if re.fullmatch(r"v?\d+\.\d+\.\d+(?:[-.][A-Za-z0-9.]+)?",version):
            result["host_version"] = version
    prompt = os.environ.get("DHODH_PUBLIC_TASK", "").strip()
    if prompt and len(prompt) <= 1000:
        secret = os.environ.get("UPSTAGE_API_KEY", "").strip()
        if (not secret or secret not in prompt) and not re.search(r"(?i)api.key|bearer |sk-|password|token=",prompt):
            result["public_task"] = prompt
    return result


def requests(archive):
    paths = []
    for pattern in ("runs/*/attempts/*/request.json", "runs/*/*final_request.json",
                    "runs/*/first_review/*final_request.json"):
        paths.extend(archive.glob(pattern))
    result = []
    for path in sorted(paths):
        packet = json.loads(path.read_bytes())
        item = dict(path=path.relative_to(archive).as_posix(), sha256=digest(path),
                    model=packet.get("model"), effort=packet.get("reasoning_effort"))
        response = path.with_name(path.name.replace("request","response"))
        if response.is_file():
            reply = json.loads(response.read_bytes())
            item.update(response_sha256=digest(response), returned=reply.get("model"),
                        usage=reply.get("usage", {}))
        result.append(item)
    return result


def exhibits(data, bundle, mapping, page):
    registry = bundle["table_registry"]
    positions = {}
    for part in page.get("placements", []):
        kind = "figures" if "interpretation_page" in part else "tables"
        positions[kind,part["number"]] = part.get("caption_page")
    result, matches = {"figures":[], "tables":[]}, {}
    for section in data["sections"]:
        for kind in ("figures","tables"):
            for item in section.get(kind, []):
                number = len(result[kind]) + 1
                if kind == "figures":
                    key = item["path"]
                else:
                    # Match both headers and values after table_id normalization.
                    keys = [key for key,spec in registry.items() if all(
                        item.get(field) == spec[field] for field in ("columns","rows"))]
                    key = keys[0] if len(keys)==1 else None
                source = mapping[kind].get(key)
                entry = dict(number=number, caption_page=positions.get((kind,number)),
                             source_key=key, linked=bool(source))
                if source:
                    entry.update(source)
                    if kind == "tables":
                        matches.setdefault(key,[]).append(fingerprint(registry[key]))
                result[kind].append(entry)
    facts = bundle["facts"]
    lead = facts["final_candidate"]["id"]
    trace = facts["course"]["candidate_trace"]
    conclusion = " ".join(data["sections"][conclusion_index(data["sections"])]["paragraphs"])
    mentioned = bool(re.search(r"(?<![A-Za-z0-9])"+re.escape(lead)+r"(?![A-Za-z0-9])",conclusion))
    ids = [str(r[0]) for r in registry.get("candidates",{}).get("rows",[])]
    core = ("initial","followup","candidates")
    signature = dict(priority=lead, candidates=ids, row_id=trace["row_id"], state_id=trace["state_id"],
                     tables={key:matches.get(key, []) for key in core})
    for kind in ("tables","figures"):
        result["linked_"+kind] = sum(entry["linked"] for entry in result[kind])
    result.update(signature=signature, evidence_sha256=fingerprint(signature),
                  priority_in_conclusion=mentioned, missing_registered_tables=sorted(registry.keys()-matches.keys()),
                  core_matches=(mentioned and lead == trace["id"] and lead in ids
                                and all(len(matches.get(key,[])) == 1 for key in core)))
    return result


def build(root, archive, delivery):
    info = dict(requests=requests(archive), status=delivery["status"], docx_sha256=delivery.get("sha256"))
    if delivery["status"] != "approved":
        # A partial checkpoint may differ from document.json. Do not attribute other content to it.
        return info
    run, = (archive/"runs").iterdir()
    def read(name):
        return json.loads((run/name).read_bytes())
    page = read("page_review.json")
    if page["docx_sha256"] != delivery["sha256"]:
        raise ValueError("Different measured file")
    bundle = read("bundle.json")
    source = root/SOURCE_MAP
    if digest(source) != bundle["hashes"][SOURCE_MAP]:
        raise ValueError("Source map differs from input")
    info.update(exhibits(read("document.json"),bundle,json.loads(source.read_bytes()),page))
    info["source_map"] = SOURCE_MAP
    info["source_map_sha256"] = digest(source)
    return info
