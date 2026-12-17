"""Check project routing and installed OpenCode registration. No session or inference."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from urllib.parse import urlencode, quote

ROOT = Path(__file__).resolve().parents[2]
MODEL = "solar-mini-4-5-261203"


def check_files(root):
    skill = root / "skill/SKILL.md"
    if list((root / "skill").rglob("SKILL.md")) != [skill]:
        raise ValueError("Expected one skill entry")
    text = skill.read_text(encoding="utf8")
    if not text.startswith("---\nname: ") or "\ndescription: " not in text.split("---",2)[1]:
        raise ValueError("Missing skill discovery fields")
    for name in ("scripts/reproduce.py","references/reproduction.md","assets/report-style.json"):
        if not (root / "skill" / name).is_file():
            raise ValueError(name)
    profile=json.loads((root/"skill/assets/solar-profile.json").read_bytes())
    if (profile['model']!=MODEL or profile['reasoning_effort']!='max'
            or profile['context_policy']!='provider_max' or profile['context_window']!='512K'
            or profile['limit']!={'context':512000,'output':128000}):
        raise ValueError("Invalid Solar Mini MAX profile")
    config = root / "skill/assets/opencode.json"
    if not config.exists():
        return "generic"
    obj = json.loads(config.read_bytes())
    provider = obj["providers"]["upstage"]
    model = provider["models"][MODEL]
    if (model.get("limit")!=profile["limit"] or obj["skills"] != ["./skill"] or obj["model"] != "upstage/" + MODEL
            or provider["env"] != ["UPSTAGE_API_KEY"]
            or provider["settings"] != {"baseURL":"https://api.upstage.ai/v1"}
            or provider["package"] != "@opencode/ai/providers/openai-compatible"
            or model["modelID"] != MODEL or model["body"] != {"reasoning_effort":"max"}):
        raise ValueError("OpenCode provider, path or MAX setting mismatch")
    return "opencode"


def registration(root):
    if check_files(root) != "opencode":
        raise ValueError("Open the folder containing opencode.json")
    exe = shutil.which("opencode.cmd" if os.name == "nt" else "opencode") or shutil.which("opencode")
    if not exe:
        raise RuntimeError("OpenCode CLI unavailable")
    env = dict(os.environ, OPENCODE_CONFIG=str(root/"skill/assets/opencode.json"), OPENCODE_DISABLE_MODELS_FETCH="true", OPENCODE_DISABLE_AUTOUPDATE="true")
    env.pop("UPSTAGE_API_KEY", None)

    def call(*args):
        return subprocess.run([exe,*args], cwd=root, env=env, capture_output=True,
                              encoding="utf8", timeout=30, check=True).stdout

    entries = json.loads(call("--standalone","debug","config"))
    info = next(o["info"] for o in entries if o.get("path") and Path(o["path"]).resolve()==root/"skill/assets/opencode.json")
    if (info["model"]["providerID"] != "upstage" or info["model"]["model"] != MODEL
            or "./skill" not in info["skills"]
            or info["providers"]["upstage"]["models"][MODEL]["limit"]["context"] != 512000
            or info["providers"]["upstage"]["models"][MODEL]["body"]["reasoning_effort"] != "max"
            or "upstage/"+MODEL not in call("--standalone","models").splitlines()):
        raise ValueError("OpenCode did not load this project's Solar MAX configuration")
    url = "/api/skill?" + urlencode({"location[directory]":str(root)},safe="",quote_via=quote)
    # The service may return built-ins before local skill discovery finishes.
    for _ in range(6):
        result = json.loads(call("api","GET",url))
        if Path(result["location"]["directory"]).resolve()!=root:
            raise ValueError("OpenCode returned another project")
        for record in result["data"]:
            if record.get("path") and Path(record["path"])==root/"skill/SKILL.md":
                if not record.get("description") or record["name"] != "screening-report":
                    raise ValueError("Skill is not advertised")
                return dict(version=call("--version").strip(),id=record["id"],name=record["name"],
                            model=MODEL,reasoning_effort="max",context="512K",generation=False)
        time.sleep(1)
    raise RuntimeError("OpenCode did not advertise the project skill")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed",action="store_true")
    args=parser.parse_args()
    print(json.dumps(registration(ROOT) if args.installed else check_files(ROOT),ensure_ascii=False))
