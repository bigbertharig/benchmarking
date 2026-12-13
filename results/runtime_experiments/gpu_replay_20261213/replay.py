"""Replay only this campaign through the optional Orchestration offline comparator."""
from pathlib import Path
import json
import sys

from verify_tiers import summarize


def evaluate(rows, recommend):
    summarize(rows)
    for model in ("tiny", "ll"):
        for depth in (4096,16384,32768):
            group = [r for r in rows if r["depth"] == depth and r["model"] == model]
            assert len({r["target"] for r in group}) == 1
            # Local grouping only. No identifiers here are portable to another rig.
            key = f"tier-replay-13:{model}:{depth}:{group[0]['target']}:pair:16"
            pairs = []
            for row in group:
                # Only the first window starts at the exact stated depth.
                w = row["windows"][0]
                pair = dict(profile=key, sample=row["case"], cleanup=row["cleanup_mib"]<=32,
                            parity=all(w[t]["tokens"]==row["control"][:16] for t in ("peer","ram")),
                            recall=all(w[t]["answer"]==row["marker"] for t in ("peer","ram")))
                for t in ("ram","peer"):
                    pair[t] = {k:w[t][k] for k in ("restore_ms","decode_ms","park_ms")}
                saved_on = "peer" if row["pos"] == 10 else "ram"
                pair[saved_on]["save_ms"] = row["windows"][1]["save_ms"]
                pairs.append(pair)
            resume = recommend(pairs, profile=key, repark=False)
            repark = recommend(pairs, profile=key, repark=True)
            assert not resume["authorized"] and not repark["authorized"]
            assert repark["preference"] is None
            print(key, resume, "repark", repark["reason"])


if __name__ == "__main__":
    sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
    from tier_replay import recommend
    evaluate(json.loads(Path(__file__).with_name("tiers.json").read_text()), recommend)
