#!/usr/bin/env python3
"""Capacity run: the most a model can do on a set of cards (NEW_MODEL_INTEGRATION.md, "Capacity run").

The rig manager plans the largest context that fits on the cards (`rigctl fit --use benchmark --profile default`,
its largest-that-fits rule), the model is loaded at exactly that context as a benchmark load (bench mode),
and two probes measure it: a short prompt (decode speed, power) and a prompt filling about --fraction of the
context with a code planted at its start, repeated at several depths (--fractions): prefill speed, time to
first token, decode speed and recall at each depth. Prompt caching is off for every probe. The record goes to results/runtime_experiments/<model>_capacity_g<cards>_ctx<context>_<date>.json (quality_ledger false), and
the model is always unloaded.

Run on the rig (it talks to the runtime port and reads nvidia-smi), as a run so it is in the rig's report:
  rigctl run-start --run capacity-NAME -- python3 \\
    /mnt/shared/plans/shoulders/benchmarking/scripts/integration/capacity_run.py MODEL [--gpus 0,1,2] [--cards N]
Cards: --gpus pins them, --cards N lets the manager pick N (smallest first), neither uses every card.
Context: the largest that fits (capped at the model's trained context), or exactly --ctx N, so runs on
different card sets compare at the same context (a bottleneck matrix: one card vs splits). --depth-of N
probes at the fractions of N instead of the loaded context: the same token counts as runs loaded at N, for a
card set that cannot hold N itself (probes that would not fit the loaded context are skipped).
--batch-size B overrides the profile's batch (the micro-batch, up to 512) for a sweep; the record name gets _bB.
--margin-mb M changes the manager's headroom per card (0: the true limit; a load that does not fit fails).
The record names its cards by UUID and link (card_details), and a won't-fit is a record too (_nofit).
"""

from __future__ import annotations

import argparse
import json
import random
import re
import shlex
import signal
import string
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RX = ROOT / "results" / "runtime_experiments"
HOST = "pi"
RIGCTL = "~/llm-gateway/tools/rigctl.py"
SHORT_PROMPT = ("Write a detailed technical explanation of how a B-tree index works in a relational database: "
                "node structure, search, insertion with node splits, deletion with merges, and why it suits disk "
                "storage. Use numbered sections and keep going until every part is covered thoroughly.")
FILLER = ("Section {n}. The rig log records routine status for each card: fan speed, temperature, power draw "
          "and memory in use. Nothing in this section changes the task. Entries repeat with new numbers, "
          "such as reading {n} at {m} watts and {k} degrees, to make the document long. ")
QUESTION_TOKENS = 256  # question, chat template and answer room left free in the context
DECODE_TOKENS = 160    # tokens generated per depth probe (forced past the answer, for a steady decode rate)
GATE8_DECODE_TOKENS = 512  # generous realistic-answer budget; a model may stop at EOS sooner
FRACTIONS = "0.1,0.25,0.5,0.75,0.9"


def issue(code: str, stage: str, summary: str, action: str, *, severity: str = "blocker",
          evidence: dict | None = None) -> dict:
    row = {"code": code, "severity": severity, "stage": stage, "summary": summary,
           "recommended_action": action}
    if evidence:
        row["evidence"] = evidence
    return row


def diagnose(record: dict, gate8: bool = False) -> dict:
    """Turn a capacity receipt into actionable Gate 8 findings."""
    issues: list[dict] = []
    error = str(record.get("error") or "")
    lower = error.lower()
    if record.get("fits") is False:
        busy = any(word in lower for word in ("busy", "leased", "conflict", "unavailable"))
        issues.append(issue(
            "admission_conflict" if busy else "fit_refused", "fit",
            "The requested cards were unavailable." if busy else "The manager rejected the requested placement.",
            "Retry after the current owner releases the cards; do not change model settings." if busy else
            "Reduce context or change the card group, then rerun the real load check.",
            evidence={"error": error}))

    load = record.get("load") or {}
    if error and not load and record.get("fits") is not False:
        oom = any(word in lower for word in ("out of memory", "cudamalloc", "allocation failed", "allocate buffer"))
        issues.append(issue(
            "runtime_oom" if oom else "runtime_load_failure", "load",
            "The runtime exhausted device memory after the fit projection passed." if oom else
            "The runtime did not reach a ready serving state.",
            "Correct the memory model and step down to a measured context boundary." if oom else
            "Inspect the runtime log, architecture support, model path, and launch arguments before retrying.",
            evidence={"error": error, "planned_context": (record.get("plan") or {}).get("ctx")}))
        if oom and (record.get("plan") or {}).get("ctx"):
            issues.append(issue(
                "memory_estimate_invalid", "fit",
                "A successful fit projection was contradicted by the real allocation.",
                "Calibrate architecture-specific KV/compute memory from the failed and nearest passing loads.",
                evidence={"planned_context": record["plan"].get("ctx"),
                          "planned_cards": record["plan"].get("cards")}))

    measured = load.get("measured") or {}
    planned_ctx = (record.get("plan") or {}).get("ctx")
    loaded_ctx = load.get("ctx_allocated")
    if load and planned_ctx and int(loaded_ctx or -1) != int(planned_ctx):
        issues.append(issue("context_mismatch", "load",
                            f"The runtime allocated context {loaded_ctx}, not the planned {planned_ctx}.",
                            "Fix argument propagation and rerun the exact fixed context before promotion.",
                            evidence={"planned_context": planned_ctx, "loaded_context": loaded_ctx}))
    if measured.get("layers") is not None and measured.get("offloaded") != measured.get("layers"):
        issues.append(issue("partial_offload", "load",
                            f"Only {measured.get('offloaded')} of {measured.get('layers')} layers were offloaded.",
                            "Use a fitting placement with full GPU offload or explicitly qualify a separate partial-offload recipe.",
                            evidence={"offloaded_layers": measured.get("offloaded"),
                                      "total_layers": measured.get("layers")}))
    planned_cards = (record.get("plan") or {}).get("cards") or []
    measured_cards = measured.get("cards") or []
    for actual in measured_cards:
        planned = next((p for p in planned_cards if p.get("gpu") == actual.get("gpu")), None)
        projected = (planned or {}).get("projected_mb")
        actual_mb = actual.get("total_mb")
        if projected and actual_mb:
            delta = actual_mb - projected
            ratio = actual_mb / projected
            if abs(delta) >= 512 and (ratio > 1.10 or ratio < 0.90):
                issues.append(issue(
                    "memory_estimate_drift", "load",
                    f"GPU {actual.get('gpu')} used {actual_mb} MiB versus {projected} MiB projected.",
                    "Feed the measured weight, KV, and compute allocation back into placement calibration.",
                    severity="warning", evidence={"gpu": actual.get("gpu"), "projected_mb": projected,
                                                   "measured_mb": actual_mb, "ratio": round(ratio, 3)}))

    if load and not record.get("short_probe"):
        issues.append(issue("short_probe_missing", "serve", "The model loaded but did not complete a basic request.",
                            "Inspect the server response and chat template before testing depth."))

    probes = record.get("depth_probes") or []
    if gate8:
        for target in (0.1, 0.9):
            probe = next((p for p in probes if abs(float(p.get("target_fraction", -1)) - target) < 0.001), None)
            if probe is None:
                issues.append(issue("depth_probe_missing", "depth",
                                    f"The required {target:.0%} depth probe is missing.",
                                    "Load the validated fixed context and rerun both required depths.",
                                    evidence={"target_fraction": target}))
                continue
            if not probe.get("recall_ok"):
                issues.append(issue("depth_recall_failed", "depth",
                                    f"The model did not recover the code at {target:.0%} depth.",
                                    "Retest a lower fixed context or investigate the prompt/template before publishing a limit.",
                                    evidence={"target_fraction": target, "prompt_tokens": probe.get("prompt_tokens"),
                                              "finish_reason": probe.get("finish_reason")}))
            elif not probe.get("final_recall_ok"):
                code = "output_truncated" if probe.get("finish_reason") == "length" else "final_answer_missing"
                issues.append(issue(code, "answer",
                                    f"Recall appeared internally at {target:.0%}, but the final answer did not contain it.",
                                    "Increase the output budget or correct reasoning/final-answer controls, then rerun unchanged depth.",
                                    evidence={"target_fraction": target, "finish_reason": probe.get("finish_reason"),
                                              "recall_in": probe.get("recall_in")}))

    cleanup = record.get("cleanup")
    if cleanup and (cleanup.get("returncode") or (cleanup.get("response") or {}).get("errors")):
        issues.append(issue("cleanup_failed", "cleanup", "The run did not prove that its resources were released.",
                            "Unload the profile, release its lease/claim, and repair cleanup before promotion.",
                            evidence=cleanup))
    elif gate8 and load and not cleanup:
        issues.append(issue("cleanup_unverified", "cleanup", "The receipt has no cleanup verification.",
                            "Rerun with the managed Gate 8 runner and preserve the cancel-owner response."))

    blockers = [row for row in issues if row["severity"] == "blocker"]
    outcome = "blocked" if blockers else ("passed" if gate8 else "observed")
    return {"mode": "gate8" if gate8 else "capacity", "outcome": outcome,
            "promotion_allowed": gate8 and not blockers, "issues": issues,
            "next_actions": list(dict.fromkeys(row["recommended_action"] for row in issues))}


def rigctl(*args: str, timeout: float = 7200) -> tuple[int, dict]:
    """rigctl on the Pi over ssh (arguments quoted for the remote shell); its JSON answer."""
    cmd = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", HOST, "python3", RIGCTL,
           *[shlex.quote(str(a)) for a in args]]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    try:
        return proc.returncode, json.loads(proc.stdout or "{}")
    except ValueError:
        return proc.returncode, {"error": {"message": (proc.stderr or proc.stdout).strip()[-500:]}}


def fit_args(model: str, gpus: list[int] | None, cards: int | None, margin_mb: int | None,
             ctx: int | None = None, batch_size: int | None = None) -> list[str]:
    """`rigctl fit` for the largest context on the chosen cards (the default profile's batch and args, or
    batch_size), or for exactly ctx."""
    args = ["fit", model, "--use", "benchmark", "--profile", "default", "--json"]
    if ctx:
        args += ["--ctx", str(ctx)]
    else:
        args += ["--context-mode", "max"]
    if batch_size:
        args += ["--batch-size", str(batch_size)]
    if gpus:
        args += ["--gpus", ",".join(str(g) for g in gpus)]
    elif cards:
        args += ["--cards", str(cards)]
    if margin_mb is not None:
        args += ["--margin-mb", str(margin_mb)]
    return args


def load_args(model: str, gpus: list[int], ctx: int, owner: str, margin_mb: int | None,
              batch_size: int | None = None, wait_seconds: int = 0) -> list[str]:
    """Load exactly what the fit planned, as a benchmark load (bench mode, no prompt cache)."""
    args = ["load-model", model, "--gpus", ",".join(str(g) for g in gpus), "--ctx", str(ctx), "--use", "benchmark",
            "--profile", "default", "--json", "--owner", owner]
    if margin_mb is not None:
        args += ["--margin-mb", str(margin_mb)]
    if batch_size:
        args += ["--batch-size", str(batch_size)]
    if wait_seconds:
        args += ["--wait", str(wait_seconds)]
    return args


def fit_with_wait(args: list[str], wait_seconds: int) -> tuple[int, dict]:
    """Retry admission conflicts for a bounded time; permanent fit failures still return immediately."""
    deadline = time.monotonic() + wait_seconds
    while True:
        rc, plan = rigctl(*args)
        error = plan.get("error") or {}
        busy = error.get("code") == 409 or error.get("rig_kind") == "conflict"
        if rc == 0 or not busy or wait_seconds <= 0:
            return rc, plan
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return rc, plan
        delay = min(10.0, remaining)
        print(f"cards busy; waiting up to {remaining:.0f}s before retrying fit", flush=True)
        time.sleep(delay)


def repeats_for(target_tokens: int, chunk_tokens: int, head_tokens: int) -> int:
    """Filler chunks that bring the prompt to target_tokens after the head (never fewer than one)."""
    return max(1, (target_tokens - head_tokens) // max(1, chunk_tokens))


def all_gpus() -> list[int]:
    out = subprocess.run(["nvidia-smi", "--query-gpu=index", "--format=csv,noheader"], capture_output=True,
                         text=True, check=True).stdout
    return [int(x) for x in out.split()]


BOARD_VENDORS = {"3842": "EVGA", "1043": "ASUS", "10de": "NVIDIA", "1462": "MSI", "19da": "Zotac", "1458": "Gigabyte"}


def card_details(gpus: list[int]) -> list[dict]:
    """Which physical card each index is on this run, and its link: indices follow PCI bus order and change when
    cards move, so a record names its cards by UUID. link_gen is the trained maximum (the current gen drops at
    idle); a card behind the board's gen 1 switch reads 1 here."""
    out = subprocess.run(["nvidia-smi", "--query-gpu=index,uuid,name,pci.sub_device_id,pci.bus_id,"
                          "pcie.link.gen.max,pcie.link.width.current", "--format=csv,noheader"],
                         capture_output=True, text=True).stdout
    found = {}
    for line in out.splitlines():
        p = [x.strip() for x in line.split(",")]
        if len(p) != 7 or not p[0].isdigit():
            continue
        sub = p[3].lower().removeprefix("0x")
        found[int(p[0])] = {"gpu": int(p[0]), "uuid": p[1], "name": p[2], "sub_device_id": p[3],
                            "board": BOARD_VENDORS.get(sub[-4:], sub[-4:]), "bus": p[4].removeprefix("00000000:"),
                            "link_gen": int(p[5]) if p[5].isdigit() else None,
                            "link_width": int(p[6]) if p[6].isdigit() else None}
    return [found[g] for g in gpus if g in found]


def post(port: int, path: str, body: dict, timeout: float) -> dict:
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=timeout))


class Sampler:
    """1 s nvidia-smi samples of the model's cards: power, temperature, utilization, memory."""

    def __init__(self, gpus: list[int]):
        self.gpus, self.rows, self._stop = gpus, [], threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        while not self._stop.is_set():
            out = subprocess.run(["nvidia-smi", "--query-gpu=index,power.draw,temperature.gpu,utilization.gpu,"
                                  "memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout
            for line in out.splitlines():
                i, p, t, u, m = [x.strip() for x in line.split(",")]
                if int(i) in self.gpus:
                    self.rows.append((int(i), float(p), float(t), float(u), float(m)))
            self._stop.wait(1.0)

    def __enter__(self) -> "Sampler":
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._stop.set()
        self._thread.join()

    def summary(self) -> list[dict]:
        out = []
        for g in self.gpus:
            s = [r for r in self.rows if r[0] == g]
            if not s:
                continue
            busy = [r for r in s if r[3] > 0] or s
            out.append({"gpu": g, "samples": len(s), "avg_power_w": round(sum(r[1] for r in busy) / len(busy), 1),
                        "peak_power_w": max(r[1] for r in s), "peak_temperature_c": max(r[2] for r in s),
                        "peak_memory_mb": max(r[4] for r in s)})
        return out


def chat(port: int, prompt: str, max_tokens: int, timeout: float, force: bool = False,
         system: str | None = None) -> tuple[dict, float]:
    """One completion with prompt caching off, so prefill is measured over the whole prompt; force keeps
    generating past the end of the answer, for a steady decode rate."""
    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    body = {"messages": messages, "temperature": 0, "max_tokens": max_tokens,
            "cache_prompt": False}
    if force:
        body["ignore_eos"] = True
    t0 = time.time()
    resp = post(port, "/v1/chat/completions", body, timeout)
    return resp, time.time() - t0


def probe_result(resp: dict, wall: float, sampler: Sampler) -> dict:
    timings, usage = resp.get("timings", {}), resp.get("usage", {})
    return {"prompt_tokens": usage.get("prompt_tokens"), "completion_tokens": usage.get("completion_tokens"),
            "prompt_tokens_per_second": round(timings.get("prompt_per_second", 0), 2),
            "generation_tokens_per_second": round(timings.get("predicted_per_second", 0), 2),
            "time_to_first_token_seconds": round(timings.get("prompt_ms", 0) / 1000, 1),
            "wall_seconds": round(wall, 1), "finish_reason": resp["choices"][0].get("finish_reason"),
            "gpu_envelope": sampler.summary()}


def final_content(answer: str) -> tuple[str, bool]:
    """Separate final text from raw reasoning, including IFM's K2 delimiter."""
    text = answer.replace("<ifm|think>", "<think>").replace("</ifm|think>", "</think>")
    prefix, closed, tail = text.rpartition("</think>")
    return ("" if "<think>" in tail else tail.strip()), bool(closed)


def depth_probe(port: int, ctx: int, fraction: float, gpus: list[int], decode_tokens: int,
                allow_eos: bool = False, concise_instruction: bool = False) -> dict:
    """A prompt of about fraction * ctx tokens with a code at its start; the model must repeat the code."""
    code = "".join(random.choice(string.ascii_uppercase) for _ in range(4)) + str(random.randint(1000, 9999))
    head = f"Remember this code: {code}. You will be asked for it at the end.\n\n"
    question = f"\n\nWhat is the code given at the very start of this document? Reply with only the code."
    chunk = FILLER.format(n=1, m=100, k=50)
    chunk_tokens = len(post(port, "/tokenize", {"content": chunk}, 60)["tokens"])
    head_tokens = len(post(port, "/tokenize", {"content": head + question}, 60)["tokens"])
    target = int(ctx * fraction) - QUESTION_TOKENS  # ctx: the loaded context, or --depth-of's reference
    n = repeats_for(target, chunk_tokens, head_tokens)
    body = "".join(FILLER.format(n=i, m=100 + i % 200, k=40 + i % 40) for i in range(n))
    prompt = head + body + question
    system = ("You are a retrieval assistant. Reply with only the requested code. "
              "Do not show reasoning or <think> tags.") if concise_instruction else None
    with Sampler(gpus) as s:
        resp, wall = chat(port, prompt, decode_tokens, timeout=4 * 3600,
                          force=not allow_eos, system=system)
    message = resp["choices"][0]["message"]
    answer = (message.get("content") or "").strip()
    # A thinking model can spend the forced tokens in its reasoning; the code counts as recalled there too.
    reasoning = (message.get("reasoning_content") or "").strip()
    final_answer, raw_think_closed = final_content(answer)
    result = probe_result(resp, wall, s)
    result.update(target_fraction=fraction, recall_code=code, answer=answer[:80],
                  answer_tail=answer[-160:], raw_think_closed=raw_think_closed,
                  final_answer=final_answer[:160], final_recall_ok=code in final_answer,
                  recall_ok=code in answer or code in reasoning,
                  recall_in="answer" if code in answer else ("reasoning" if code in reasoning else None))
    return result


def fits_depth(depth_ctx: int, fraction: float, loaded_ctx: int, decode_tokens: int) -> bool:
    """A probe at fraction of depth_ctx fits a runtime loaded at loaded_ctx (with room for the answer)."""
    return int(depth_ctx * fraction) + decode_tokens <= loaded_ctx


def slug(model: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", model.replace(":", "_").replace(".", "_"))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("model")
    cards = ap.add_mutually_exclusive_group()
    cards.add_argument("--gpus", help="pin these cards, e.g. 0,1,2,3")
    cards.add_argument("--cards", type=int, help="let the manager pick this many cards")
    ap.add_argument("--ctx", type=int, help="load at exactly this context instead of the largest that fits")
    ap.add_argument("--depth-of", type=int, help="probe at fractions of this context (match runs loaded at it)")
    ap.add_argument("--fractions", default=FRACTIONS, help="depth probes as shares of the context, comma separated")
    ap.add_argument("--decode-tokens", type=int,
                    help="maximum generated tokens per depth probe (default: 160, or 512 with --gate8)")
    ap.add_argument("--allow-eos", action="store_true",
                    help="let depth probes stop at EOS for realistic answers (default forces full decode budget)")
    ap.add_argument("--concise-instruction", action="store_true",
                    help="ask depth probes for only the code, with no visible reasoning (changes the prompt)")
    ap.add_argument("--margin-mb", type=int, help="headroom per card for the fit (manager default when omitted)")
    ap.add_argument("--batch-size", type=int, help="override the profile's batch (the micro-batch, up to 512): a sweep")
    ap.add_argument("--wait-seconds", type=int, default=0,
                    help="wait this long for pinned cards that are busy (default: fail immediately)")
    ap.add_argument("--skip-depth", action="store_true", help="only the load and the short probe")
    ap.add_argument("--gate8", action="store_true",
                    help="enforce the onboarding gate: fixed ctx, 10%/90% final recall, EOS, and cleanup")
    ap.add_argument("--out", help="record path (default results/runtime_experiments/...)")
    a = ap.parse_args()
    if a.decode_tokens is None:
        a.decode_tokens = GATE8_DECODE_TOKENS if a.gate8 else DECODE_TOKENS
    if a.decode_tokens < 1:
        ap.error("--decode-tokens must be positive")
    if a.wait_seconds < 0:
        ap.error("--wait-seconds cannot be negative")
    if a.gate8:
        fractions = [float(f) for f in a.fractions.split(",")]
        if not a.ctx:
            ap.error("--gate8 requires --ctx from the validated Phase 2 receipt")
        if a.skip_depth:
            ap.error("--gate8 cannot use --skip-depth")
        if not a.allow_eos:
            ap.error("--gate8 requires --allow-eos so final-answer behavior is measured")
        if not all(any(abs(found - required) < 0.001 for found in fractions) for required in (0.1, 0.9)):
            ap.error("--gate8 requires both 0.1 and 0.9 in --fractions")

    gpus = [int(g) for g in a.gpus.split(",")] if a.gpus else (None if a.cards else all_gpus())
    rc, plan = fit_with_wait(fit_args(a.model, gpus, a.cards, a.margin_mb, a.ctx, a.batch_size), a.wait_seconds)
    if rc != 0 or not plan.get("fits"):
        reason = str((plan.get("error") or {}).get("message") or plan.get("reason") or "").removeprefix("won't fit: ")
        print(f"won't fit: {reason}", file=sys.stderr)
        # Every failed fit needs a terminal receipt, including admission errors,
        # so the capacity watcher can report failure instead of waiting forever.
        record_gpus = gpus or []
        write_record({**base_record(a, record_gpus, plan), "fits": False, "reason": reason,
                      "ctx_requested": a.ctx, "error": reason if rc != 0 else None},
                     a, record_gpus, a.ctx or plan.get("ctx"))
        return 4
    gpus, ctx = plan["gpus"], int(plan["ctx"])
    print(f"plan: {a.model} on GPU {gpus} at ctx {ctx} ({plan.get('ctx_limit')}), split {plan.get('tensor_split')}",
          flush=True)

    owner = f"capacity-{slug(a.model)}"[:64]
    # A stopped run (rigctl run-stop, SIGTERM) still cleans up: the finally blocks below run.
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(SystemExit(143)))
    t0 = time.time()
    try:
        rc, loaded = rigctl(*load_args(a.model, gpus, ctx, owner, a.margin_mb, a.batch_size, a.wait_seconds),
                            timeout=7200 + a.wait_seconds)
    except BaseException:
        rigctl("cancel-owner", owner, "--reason", "capacity run stopped while loading", timeout=900)
        raise
    load_s = round(time.time() - t0, 1)
    if rc != 0 or loaded.get("state") != "ready":
        reason = str((loaded.get("error") or {}).get("message") or loaded.get("state") or f"exit {rc}")
        print(f"load failed: {reason}", file=sys.stderr)
        rigctl("cancel-owner", owner, "--reason", "capacity run load failed", timeout=900)
        write_record({**base_record(a, gpus, plan), "error": f"load failed: {reason}"}, a, gpus, ctx)
        return 1
    port, profile = int(loaded["port"]), loaded["profile"]
    print(f"loaded {profile} on :{port} in {load_s}s, ctx {loaded.get('ctx')}", flush=True)

    record = {
        **base_record(a, gpus, plan),
        "load": {"seconds": load_s, "profile": profile, "port": port, "ctx_allocated": loaded.get("ctx"),
                 "measured": loaded.get("measured")},
    }
    try:
        with Sampler(gpus) as s:
            resp, wall = chat(port, SHORT_PROMPT, 512, timeout=1800)
        record["short_probe"] = probe_result(resp, wall, s)
        print(f"short: decode {record['short_probe']['generation_tokens_per_second']} tok/s", flush=True)
        if not a.skip_depth:
            record["depth_probes"] = []
            loaded_ctx = int(loaded.get("ctx") or ctx)
            depth_ctx = a.depth_of or loaded_ctx
            for fraction in sorted(float(f) for f in a.fractions.split(",")):
                if not fits_depth(depth_ctx, fraction, loaded_ctx, a.decode_tokens):
                    print(f"depth {fraction:.2f} of {depth_ctx}: skipped, more than the loaded ctx {loaded_ctx}",
                          flush=True)
                    continue
                lp = depth_probe(port, depth_ctx, fraction, gpus, a.decode_tokens,
                                 a.allow_eos, a.concise_instruction)
                record["depth_probes"].append(lp)
                print(f"depth {fraction:.2f}: {lp['prompt_tokens']} prompt tokens, prefill "
                      f"{lp['prompt_tokens_per_second']} tok/s, first token {lp['time_to_first_token_seconds']} s, "
                      f"decode {lp['generation_tokens_per_second']} tok/s, recall "
                      f"{'ok' if lp['recall_ok'] else 'FAILED'}", flush=True)
    except Exception as exc:  # keep what was measured; the unload below still runs
        record["error"] = f"{type(exc).__name__}: {exc}"
        print(f"probe failed: {record['error']}", file=sys.stderr)
    finally:
        cleanup_rc, cleanup = rigctl("cancel-owner", owner, "--reason", "capacity run complete", timeout=900)
        record["cleanup"] = {"returncode": cleanup_rc, "response": cleanup}
        if cleanup_rc != 0 or cleanup.get("errors"):
            detail = cleanup.get("errors") or cleanup.get("error") or f"exit {cleanup_rc}"
            record["error"] = f"{record.get('error', '')} cleanup failed: {detail}".strip()
            print(record["error"], file=sys.stderr)

    diagnosis = diagnose(record, a.gate8)
    record["gate8_diagnosis"] = diagnosis
    write_record(record, a, gpus, loaded.get("ctx") or ctx)
    return 1 if "error" in record or (a.gate8 and diagnosis["outcome"] != "passed") else 0


def base_record(a, gpus: list[int], plan: dict) -> dict:
    return {
        "schema_version": 2,
        "kind": "capacity",
        "quality_ledger": False,
        "recorded_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "purpose": "Capacity run: the largest context on these cards and how the model runs at it.",
        "methodology": {"id": "llama-server/capacity", "version": "1.1.0", "sampling_interval_seconds": 1,
                        "plan": ("rigctl fit --use benchmark --profile default "
                                 + (f"--ctx {a.ctx} (fixed)" if a.ctx else "--context-mode max (largest that fits)")),
                        "depth_fractions": [float(f) for f in a.fractions.split(",")],
                        "depth_of_ctx": a.depth_of,
                        "decode_tokens_per_depth_probe": a.decode_tokens, "allow_eos": a.allow_eos,
                        "concise_instruction": a.concise_instruction,
                        "wait_seconds": a.wait_seconds,
                        "cache_prompt": False,
                        "batch_size_override": a.batch_size, "gate8_enforced": a.gate8},
        "model": a.model,
        "ubatch": plan.get("ubatch"),  # the micro-batch the manager planned (the profile's, or the override)
        "cards": gpus,
        "card_details": card_details(gpus),
        "plan": {k: plan.get(k) for k in ("ctx", "ctx_limit", "tensor_split", "margin_mb", "weights_mb", "n_ctx_train",
                                          "cards", "gguf_path", "runtime_backend", "registry_profile",
                                          "source_sha256")},
    }


def write_record(record: dict, a, gpus: list[int], ctx) -> Path:
    record.setdefault("gate8_diagnosis", diagnose(record, getattr(a, "gate8", False)))
    stamp = datetime.now().strftime("%Y%m%d")
    out = Path(a.out) if a.out else RX / (f"{slug(a.model)}_capacity_g{'-'.join(str(g) for g in gpus)}"
                                          f"_ctx{ctx or 'max'}{f'_b{a.batch_size}' if a.batch_size else ''}"
                                          f"{'_nofit' if record.get('fits') is False else ''}"
                                          f"_{stamp}.json")
    record["experiment_id"] = out.stem
    out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(f"record: {out}")
    # Keep the generated runtime reference current (results/RUNTIME_REFERENCE.md).
    subprocess.run([sys.executable, str(ROOT / "scripts" / "active" / "build_runtime_reference.py")], check=False)
    return out


if __name__ == "__main__":
    raise SystemExit(main())
