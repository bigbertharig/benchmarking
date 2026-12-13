"""Validate this campaign independently. Optionally compare using Orchestration."""
from pathlib import Path
from statistics import median
from math import isfinite
import json
import sys

TIERS = ("ram", "peer")
PHASES = ("restore_ms", "decode_ms", "save_ms", "park_ms")
ROOT = Path(__file__).resolve().parent


def pair(row):
    # Grouping is confined to the same rig, native build and campaign.
    profile = f"repark-13:{row['model']}:{row['target']}:{row['depth']}:pair:16"
    if len(row["control"]) != 32 or row["seed_bytes"] <= 0:
        raise ValueError("Incomplete control or seed")
    data = dict(profile=profile, sample=row["sample"],
                cleanup=0 <= row["cleanup_mib"] <= 32,
                recall=row["marker"] == row["answer"], parity=True)
    for tier in TIERS:
        path = row[tier]
        if path["advanced_bytes"] <= row["seed_bytes"]:
            raise ValueError("Checkpoint did not advance")
        data["parity"] &= (len(path["first"]) == len(path["second"]) == 16
                           and path["first"] + path["second"] == row["control"])
        data["recall"] &= path["answer"] == row["marker"]
        data[tier] = {phase: path[phase] for phase in PHASES}
        if not all(type(v) in (float, int) and isfinite(v) and v > 0 for v in data[tier].values()):
            raise ValueError("Invalid timing")
    if not (data["parity"] and data["recall"] and data["cleanup"]):
        raise ValueError("State, answer or cleanup gate failed")
    return data


def verify(receipt, recommend=None):
    rows = receipt["rows"]
    expected = json.loads((ROOT.parent / "queue.json").read_text())
    groups = {}
    seen = set()
    for row in rows:
        cfg = expected[row["sample"]]
        k, = [k for k, plan in cfg["plans"].items() if plan[0] == row["model"]]
        identity = (row["sample"], k)
        if (identity in seen or cfg["depth"] != row["depth"] or cfg["pos"] != row["pos"]
                or cfg["targets"][k] != row["target"] or cfg["markers"][k] != row["marker"]):
            raise ValueError("Duplicate or mismatched sample")
        seen.add(identity)
        p = pair(row)
        groups.setdefault(p["profile"], []).append(p)
    failure = receipt["failure"]
    terminal = receipt["terminal"]
    failed = failure["sample"]
    statuses = dict.fromkeys(expected, "pass")
    statuses["d32768p90"] = "fail"
    if (terminal["results"] != statuses or terminal["restoration"] != "restored"
            or terminal["exit"] != 2 or failed != "d32768p90"
            or failure["error"] != "second window"
            or seen != {(n,k) for n in expected if n != failed for k in ("a","b")}):
        raise ValueError("Unexpected coverage")
    for k in ("a","b"):
        detail = failure["models"][k]
        a, b = detail["control"], detail["replay"]
        differences = [i+1 for i,(x,y) in enumerate(zip(a,b,strict=True)) if x!=y]
        if (len(a) != 32 or detail["used"] != 32800 or detail["saved"] != detail["restored"]
                or detail["answer"] != expected[failed]["markers"][k]
                or detail["control_answer"] != detail["answer"]
                or differences[:1] != ([29] if k=="b" else [])):
            raise ValueError("Unexpected failure signature")
    print("Historical exit 2 confirmed. 32K held, first Llama difference at token 29.")
    for depth in (4096, 16384):
        samples = [r for r in rows if r["depth"] == depth]
        for tier in TIERS:
            print(depth, tier, "median restore+decode, save, full cycle (ms)",
                  *[round(median(sum(r[tier][k] for k in keys) for r in samples))
                    for keys in (PHASES[:2], PHASES[2:3], PHASES)])
    if recommend:
        for key, pairs in sorted(groups.items()):
            if len(pairs) != 2:
                print(key, "held: missing matched position")
                continue
            actions = []
            for repark in (False, True):
                result = recommend(pairs, profile=key, repark=repark)
                if result["authorized"] is not False:
                    raise ValueError("Offline ranking cannot grant access")
                actions.append(result["preference"] or result["reason"])
            print(key, "resume / repark", *actions)


if __name__ == "__main__":
    rank = None
    if len(sys.argv) > 1:
        sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
        from tier_replay import recommend as rank
    verify(json.loads((ROOT / "pairs.json").read_text()), rank)
