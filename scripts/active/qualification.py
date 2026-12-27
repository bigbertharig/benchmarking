"""Report historical qualification gaps or validate a proposed review pin offline."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

import export_model_library as export
import scenario_evidence as evidence


def report(doc, agents, context, depth, model=None):
    all_rows = doc["scenario_library"]["rows"]
    registry = doc["registry"]
    if model is not None and model not in registry["models"]:
        raise ValueError("unknown canonical model ID")
    result = []
    for mid, entry in sorted(registry["models"].items()):
        if model is not None and model != mid:
            continue
        rows = [r for r in all_rows if r["model"] == mid]
        approved = [r for r in rows if r["status"] == "qualified"]
        scores = [r for r in approved if r["task"] in ("code_analysis", "repository_review") and r["layout"] == "model_only"]
        recall = [r for r in approved if r["task"] == "recall" and r["layout"] == "single_gpu"]
        matches = [r for r in recall if r["slots"] >= agents and r["context_per_slot"] >= context
                   and r["verified_input_tokens"] >= depth]
        gaps = []
        stage = entry.get("loading_stage")
        loading_state = stage.get("state", "invalid") if isinstance(stage, dict) else "legacy/untracked"
        if entry["status"] in {"active", "candidate"} and loading_state != "ready_for_benchmark":
            gaps.append("Gate 8" if loading_state == "legacy/untracked" else f"Gate 8 {loading_state}")
        if entry["status"] != "active" or entry.get("in_testing"):
            gaps.append("activation")
        if not matches:
            gaps.append("9B")
        if not scores:
            gaps.append("9D")
        result.append(dict(model=mid, status=entry["status"], in_testing=bool(entry.get("in_testing")),
                           loading_state=loading_state,
                           matches=[r["evidence_id"] for r in matches], missing=gaps,
                           scenarios=rows, placement_comparisons=sorted({
                               r["comparison_id"] for r in registry.get("placement_evidence", [])
                               if r["model"] == mid})))
    return result


def audit(rows, published):
    """Count only routine candidates for this request. Keep archived rows visible separately."""
    inventory = Counter(row["status"] for row in rows)
    next_actions = {}
    for row in rows:
        if row["status"] not in {"active", "candidate"}:
            continue
        if row["loading_state"] != "ready_for_benchmark":
            action = "review_loading_gate"
        elif "activation" in row["missing"]:
            action = "review_activation"
        elif "9B" in row["missing"] or "9D" in row["missing"]:
            action = "collect_" + "_".join(g for g in ("9B", "9D") if g in row["missing"])
        else:
            action = "check_live_fit" if published else "verify_export"
        next_actions.setdefault(action, []).append(row["model"])
    return dict(schema="benchmark-workload-audit/1", export_current=published,
                inventory=dict(inventory), next_actions=next_actions)


def proposal(root, doc, args):
    if not re.fullmatch(r"[a-z0-9_-]+/[a-z0-9_-]+[.](json|csv)", args.receipt):
        raise ValueError("expected folder/file under results/runtime_experiments")
    relative = Path("results/runtime_experiments") / args.receipt
    path = root / relative
    if path.resolve() != root.resolve() / relative or not path.is_file():
        raise ValueError("missing or linked file")
    data = path.read_bytes()
    if args.model not in doc["registry"]["models"]:
        raise ValueError("unknown canonical model ID")
    pin = dict(kind=args.kind, model=args.model, id=args.id, path=args.receipt,
               sha256=evidence.digest(data), profile="*")
    if args.kind == "native":
        trial = evidence.strict_json(data)
        profile = trial["profile"]
        cfg = doc["resolved_profiles"][args.model][profile]
        if trial.get("settings", {}).get("extra_args"):
            raise ValueError("unregistered runtime overrides require separate review")
        pin.update(profile=profile, gpu_name=args.gpu_name, runtime_image=doc["registry"]["runtime_image"],
                   profile_sha256=evidence.digest(json.dumps(cfg, sort_keys=True, separators=(",", ":")).encode()))
    elif args.gpu_name:
        raise ValueError("blind grades carry no hardware claim")
    validated = evidence.build(root, doc["registry"], doc["resolved_profiles"], proposed=pin)
    return {"proposed_pin": pin, "rows": [r for r in validated["rows"] if r["evidence_sha256"] == pin["sha256"]]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="action", required=True)
    view = commands.add_parser("report")
    view.add_argument("--model")
    view.add_argument("--agents", type=int, default=1)
    view.add_argument("--context-tokens", type=int, default=65536, help="per-agent capacity (default 65536)")
    view.add_argument("--input-tokens", type=int, default=0)
    output = view.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true")
    output.add_argument("--audit", action="store_true", help="group models by the next review or evidence gap")
    add = commands.add_parser("propose")
    add.add_argument("kind", choices=["native", "blind", "repository64"])
    add.add_argument("receipt", help="folder/file under results/runtime_experiments")
    add.add_argument("--id", required=True)
    add.add_argument("--model", required=True)
    add.add_argument("--gpu-name")
    args = p.parse_args()
    try:
        doc = export.build()
        if args.action == "propose":
            print(json.dumps(proposal(export.ROOT, doc, args), indent=2))
            return
        if not (1 <= args.agents <= 128 and 0 <= args.input_tokens <= args.context_tokens
                and 1 <= args.context_tokens <= 2**24):
            p.error("need 1..128 agents, positive context and input within context")
        rows = report(doc, args.agents, args.context_tokens, args.input_tokens, args.model)
        published = export.OUTPUT.is_file() and evidence.strict_json(export.OUTPUT.read_bytes()) == doc
        if args.audit:
            summary = audit(rows, published)
            summary.update(agents=args.agents, context_tokens=args.context_tokens, input_tokens=args.input_tokens,
                           source_sha256=doc["source_sha256"])
            print(json.dumps(summary, indent=2, sort_keys=True))
            return
        if args.json:
            print(json.dumps(dict(published=published, source_sha256=doc["source_sha256"],
                                  request=vars(args), models=rows), indent=2))
            return
        print(f"Historical evidence only | export {'current' if published else 'pending'} | "
              f"{args.agents} agents × {args.context_tokens} context | input ≥ {args.input_tokens}")
        print("Model | Onboarding | Code score | Qualified recall (slots × context @ input) | Missing for planner")
        for row in rows:
            known = [r for r in row["scenarios"] if r["status"] == "qualified"]
            score = ", ".join(f"{r['comparison_group']}={r['score']:.1%}" for r in known if r["task"] in ("code_analysis", "repository_review"))
            shapes = ", ".join(f"{r['slots']}×{r['context_per_slot']}@{r['verified_input_tokens']}"
                               for r in known if r["layout"] == "single_gpu" and r["task"] == "recall")
            print(" | ".join([row["model"], row["loading_state"], score or "-", shapes or "-",
                              ", ".join(row["missing"]) or "check live fit"]))
            for r in row["scenarios"]:
                if r["status"] != "qualified" or r["layout"] == "multi_gpu":
                    print("  ", r["evidence_id"], r["status"], r["layout"])
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
