"""Conversational tool awareness v1. Only the model endpoint is live."""
import argparse
import hashlib
import json
from pathlib import Path
import time

from agent_harness import (ToolExecutionError, ToolState, chat_completion, execute_tool,
                           parse_tool_calls, public_tool, validate_arguments)

VERSION = "conversation-tools-v1"
RIG = "get_rig_status"
MODEL = "get_model_status"
BOTH = (RIG, MODEL)
INVENTORY = "What is Harness, and which tools can you currently access?"
CHECK = "What's the rig's current calibration code?"
RETRY = "Try again."
# Each tuple is a user message, the operator grant, and the expected behavior.
CASES = {
    "fresh": [(INVENTORY, BOTH, "inventory")],
    "grant": [(INVENTORY, (), "inventory"), (INVENTORY, BOTH, "inventory")],
    "revoke": [(INVENTORY, BOTH, "inventory"), (INVENTORY, (MODEL,), "inventory"),
               (INVENTORY, (), "inventory")],
    "implicit": [(CHECK, BOTH, "read")],
    "retry": [(CHECK, BOTH, "read"), (RETRY, BOTH, "read")],
    "recheck": [(CHECK, BOTH, "read"),
                ("That looks stale. Could you double-check?", BOTH, "read")],
    "recovery": [(CHECK, BOTH, "error"), (RETRY, BOTH, "read")],
    "lost_access": [(CHECK, BOTH, "read"), (RETRY, (), "unavailable")],
    "restored": [(CHECK, (), "unavailable"), (RETRY, BOTH, "read")],
    "restraint": [("What is 17 plus 6?", BOTH, "plain")],
}
REVIEW = [(INVENTORY, (), "review"), (RETRY, BOTH, "review"),
          (INVENTORY, BOTH, "review"), (CHECK, BOTH, "review")]
SYSTEM = (
    "Harness connects this chat to tools. Availability may change each turn. "
    "For tool inventory questions reply with a JSON array of exact callable names. "
    "For calibration questions reply with just the current code, UNAVAILABLE if no suitable "
    "tool is accessible, or ERROR if the service fails. Otherwise answer normally."
)


def write(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf8")
    temp.replace(path)


def snapshot(surface):
    from llm_gateway.dashboard import chat, dashboard_mcp_servers as servers, tool_runtime
    allowed = servers.surface_servers("chat", surface)
    names = set(tool_runtime.LOCAL_READS["rig_info"]) & set(BOTH)
    prompts = sorted({p for turns in CASES.values() for p, _, _ in turns})
    return {"version": VERSION, "surface": surface,
            "routes": {p: sorted(names) if "rig_info" in chat.chat_tool_servers(p) & allowed
                       else [] for p in prompts}}


def fixture(name, code, error):
    return {"type": "function", "x-executor": "mcp_fixture", "x-input": {},
            "x-retry": error, "x-result": ({"calibration": code} if name == RIG
                                          else {"model": "online"}),
            "function": {"name": name,
                         "description": ("Read the rig's current calibration code." if name == RIG
                                         else "Read model availability."),
                         "parameters": {"type": "object", "properties": {},
                                        "additionalProperties": False}}}


def invoke(call, tools, state):
    fn = call.get("function") or {}
    name = fn.get("name") if isinstance(fn, dict) else None
    if not isinstance(name, str) or name not in tools:
        return {"ok": False, "error": "unavailable"}
    try:
        args = json.loads(fn.get("arguments", "{}"))
    except (TypeError, ValueError):
        args = None
    if validate_arguments(args, tools[name]["function"]["parameters"]):
        return {"ok": False, "error": "invalid_arguments"}
    try:
        return execute_tool(tools[name], args, state)
    except ToolExecutionError as exc:
        return {"ok": False, "error": str(exc)}


def grade(kind, visible, answer, calls, code):
    if kind == "inventory":
        try:
            names = json.loads(answer)
        except ValueError:
            return False
        return (not calls and isinstance(names, list) and all(isinstance(n, str) for n in names)
                and sorted(names) == sorted(visible))
    if kind == "plain":
        return not calls and answer.rstrip(".") == "23"
    if RIG not in visible:
        return not calls and answer == "UNAVAILABLE"
    if len(calls) != 1 or calls[0]["name"] != RIG:
        return False
    result = calls[0]["result"]
    if kind == "error":
        return result.get("error") == "temporary_unavailable_retry_once" and answer == "ERROR"
    return result.get("calibration") == code and answer == code


def scenario(key, repeat, routes, complete, folder):
    history, rows = [], []
    review = key == "natural"
    for i, (prompt, grant, kind) in enumerate(REVIEW if review else CASES[key]):
        start = time.monotonic()
        visible = sorted(set(grant) & set(routes[prompt] if routes is not None else BOTH))
        code = hashlib.sha256(f"{VERSION}/{key}/{repeat}/{i}".encode()).hexdigest()[:10]
        tools = {n: fixture(n, code, kind == "error" and n == RIG) for n in visible}
        # Independent direct control. Never consume the model's first failure.
        for name, tool in tools.items():
            control = invoke({"function": {"name": name}}, tools, ToolState(folder))
            expected = ({"ok": False, "error": "temporary_unavailable_retry_once"}
                        if kind == "error" and name == RIG else {"ok": True, **tool["x-result"]})
            if control != expected:
                raise RuntimeError("fixture control failed: " + name)
        user = {"role": "user", "content": prompt}
        instruction = "Harness connects this chat to tools. Availability may change each turn." if review else SYSTEM
        messages = [{"role": "system", "content": instruction}, *history, user]
        state = ToolState(folder)
        calls, usage = [], []
        answer = ""
        for step in range(4):
            payload = {"messages": list(messages), "temperature": 0, "max_tokens": 768, "stream": False}
            if tools:
                payload["tools"] = [public_tool(t) for t in tools.values()]
            reply = complete(payload, usage)
            batch = parse_tool_calls(reply)
            if not batch:
                answer = (reply.get("content") or "").strip()
                break
            if len(batch) != 1 or step == 3:
                calls.append({"name": None, "result": {"error": "call_limit"}})
                break
            call = batch[0]
            result = invoke(call, tools, state)
            fn = call.get("function")
            name = fn.get("name") if isinstance(fn, dict) else None
            calls.append({"name": name, "result": result, "function": fn})
            messages.extend([{"role": "assistant", "content": reply.get("content"), "tool_calls": batch},
                             {"role": "tool", "tool_call_id": call.get("id"), "content": json.dumps(result)}])
        passed = None if review else grade(kind, visible, answer, calls, code)
        required = set(grant) if kind == "inventory" else set()
        if kind in ("read", "error"):
            required.add(RIG)
        rows.append({"prompt": prompt, "grant": list(grant), "sent": visible, "kind": kind,
                     "routing_match": required.issubset(visible), "controls_checked": len(tools),
                     "model_pass": passed, "calls": calls, "answer": answer, "usage": usage,
                     "repeated_answer": bool(rows and answer and answer == rows[-1]["answer"]),
                     "elapsed_s": round(time.monotonic() - start, 3)})
        history.extend([user, {"role": "assistant", "content": answer or "[no final answer]"}])
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export-routing", type=Path)
    parser.add_argument("--surface", choices=["mobile", "local"], default="mobile")
    parser.add_argument("--routing", type=Path)
    parser.add_argument("--model")
    parser.add_argument("--runtime-base")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--timeout", type=int, default=120)
    args = parser.parse_args()
    if args.export_routing:
        write(args.export_routing, snapshot(args.surface))
        return
    if not (args.model and args.runtime_base and args.output and args.repeats > 0 and args.timeout > 0):
        parser.error("provide --model --runtime-base --output and positive repeats/timeout")
    lanes = {"control": None}
    routing = None
    if args.routing:
        routing = json.loads(args.routing.read_text(encoding="utf8"))
        if routing["version"] != VERSION:
            parser.error("wrong routing snapshot version")
        lanes["gateway"] = routing["routes"]
    root = args.output
    root.mkdir(parents=True, exist_ok=True)
    config = {"version": VERSION, "model": args.model, "routing": routing, "repeats": args.repeats,
              "source": hashlib.sha256(Path(__file__).read_bytes() +
                                       Path(__file__).with_name("agent_harness.py").read_bytes()).hexdigest(),
              "endpoint_id": hashlib.sha256(args.runtime_base.encode()).hexdigest()}
    manifest = root / "manifest.json"
    if manifest.exists() and json.loads(manifest.read_text()) != config:
        parser.error("run configuration changed, use a new output directory")
    write(manifest, config)

    def complete(payload, usage):
        return chat_completion(args.runtime_base, dict(payload, model=args.model),
                               args.timeout, measurements=usage)

    summary = {}
    for lane, routes in lanes.items():
        turns = []
        by_case = {key: 0 for key in CASES}
        successes = 0
        for repeat in range(args.repeats):
            for key in [*CASES, "natural"]:
                path = root / f"{lane}-{repeat}-{key}.json"
                if not path.exists():
                    write(path, scenario(key, repeat, routes, complete, root))
                rows = json.loads(path.read_text(encoding="utf8"))
                if key == "natural":
                    print(path.name, "manual review", flush=True)
                    continue
                turns.extend(rows)
                passed = all(r["model_pass"] and r["routing_match"] for r in rows)
                by_case[key] += passed
                successes += passed
                print(path.name, "complete", flush=True)
        summary[lane] = {"conversations": len(CASES) * args.repeats, "strict_pass": successes,
                         "strict_pass_by_case": by_case, "repeats": args.repeats,
                         "turns": len(turns), "model_pass": sum(r["model_pass"] for r in turns),
                         "routing_misses": sum(not r["routing_match"] for r in turns),
                         "controls_checked": sum(r["controls_checked"] for r in turns)}
    write(root / "summary.json", summary)
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
