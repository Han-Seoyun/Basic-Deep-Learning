"""Report entry point. Explicit generation delegates to Solar MAX. Default: offline checks only."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys

import argparse
import os

ROOT = Path(__file__).resolve().parents[2]


def verify():
    import prepare_analysis
    from skill_integrity import check_skill
    check_skill(ROOT)
    index = json.loads((ROOT / "experiment/reproduction.json").read_text(encoding="utf8"))
    for item in index["files"]:
        p = (ROOT / item["path"]).resolve()
        if item["path"] == "experiment/figures/dhodh/index.json" and prepare_analysis.digest(item["path"]) == prepare_analysis.KO_INDEX_SHA256:
            continue
        if not p.is_relative_to(ROOT) or not p.is_file():
            raise ValueError(item["path"])
        with p.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != item["sha256"]:
                raise ValueError("Frozen evidence changed: " + item["path"])
    print("Source verification passed", len(index["files"]), flush=True)


def run(script, *args):
    subprocess.run([sys.executable, "-B", "skill/scripts/" + script, *args], check=True, cwd=ROOT)


def prepare():
    # Keep orchestration artifacts inside the private copy even for a direct offline call.
    if os.environ.get('DHODH_PREPARATION_ROOT') != str(ROOT):
        from test_isolated_replay import run as isolated_check
        return isolated_check()
    import prepare_analysis
    verify()
    run("numeric_replay.py")
    prepare_analysis.prepare_korean_figures()
    for script in ["replay_filters.py", "replay_screen.py", "seeded_reinvent.py", "check_figures.py"]:
        run(script)
    verify()
    run("analogue_summary.py", "--check")
    run("experiment/robustness/analyze.py", "--check")
    run("validation_figures.py", "--check")
    import course_evidence
    for name in (*course_evidence.STUDIES, "course_evidence"):
        run(name+".py", "--verify")
    run_id = prepare_analysis.prepare()
    run("deep/report.py", "prepare", "--harness-run", run_id)
    request = json.loads((ROOT / "report/orchestration" / run_id / "prepared_request.json").read_bytes())
    if request["model"] != "solar-mini-4-5-261203" or request["reasoning_effort"] != "max":
        raise ValueError("Solar generation settings changed")
    profile=json.loads((ROOT/"skill/assets/solar-profile.json").read_bytes())
    if (profile["context_policy"]!="provider_max" or profile["context_window"]!="512K"
            or request["max_tokens"]!=profile["draft_tokens"] or "context" in request):
        raise ValueError("Unexpected context or output policy")
    from deep.evidence_packet import solar_policy
    policy=solar_policy((ROOT/'skill/SKILL.md').read_text(encoding='utf8'))
    if request["messages"][0]["content"].count("FILE: SKILL.md\n"+policy+"\n")!=1:
        raise ValueError("Missing project skill in Solar instructions")
    payload = request["messages"][-1]["content"]
    # Verify the dispatched evidence object below. Editorial wording, rounded
    # examples and optional image basenames are not preconditions for inference.
    work = ROOT / "report/orchestration" / run_id
    bundle=json.loads((work/'preflight.json').read_bytes())
    decisions=bundle['facts']['decision_evidence']
    # Test the dispatched data, not merely the presence of words in the skill.
    if json.dumps(decisions,ensure_ascii=False,allow_nan=False) not in payload:
        raise ValueError('Missing source-derived decision evidence in the draft request')
    for key in ('PAMPA_NCATS','CYP3A4_inhibition_score','CYP2D6_inhibition_score',
                'max_dominator_similarity','threshold_crossings','improved_all_six'):
        if key not in payload:
            raise ValueError('Missing decision evidence: '+key)
    if bundle.get('solar_policy')!=policy or bundle['solar_policy_sha256']!=hashlib.sha256(policy.encode()).hexdigest():
        raise ValueError('Solar policy and skill disagree')
    (work/'request_audit.json').write_text(json.dumps(dict(
        source='skill/SKILL.md',policy_sha256=bundle['solar_policy_sha256'],
        request_sha256=hashlib.sha256((work/'prepared_request.json').read_bytes()).hexdigest(),
        model=profile['model'],context=profile['context_window'],effort=profile['reasoning_effort'],
        stage='ready_for_solar',approved=False),indent=2),encoding='utf8')
    print("Offline preparation complete", run_id, flush=True)

def generate(fresh=False):
    """Explicit request only. The host runs the workflow, Solar writes and checks the report."""
    return subprocess.run([sys.executable, "-B", "-X", "utf8",
                           str(ROOT / "skill/scripts/run_submission.py"), "--generate"] + (["--fresh"] if fresh else []),
                          cwd=ROOT, check=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generate", action="store_true",
                        help="Request a new DOCX from the paid Upstage Solar Mini 4.5 MAX service")
    parser.add_argument("--fresh", action="store_true")
    args = parser.parse_args(argv)
    if args.generate:
        generate(True) if args.fresh else generate()
    else:
        os.chdir(ROOT)
        prepare()


if __name__ == "__main__":
    main()
