#!/usr/bin/env python3
"""Qualify selected GPU hardware using an admitted local llama endpoint.

The runtime owner must load and lease each endpoint first. This runner owns the
repeatable stimulus, telemetry, safety stop, and durable qualification receipt.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
import shutil
import signal
import shlex
import subprocess
from pathlib import Path
import sys
import threading
import time
from urllib.parse import urlparse
from urllib.request import Request, urlopen

def snapshot(selection: str) -> dict:
    """Read the Orchestration-owned accelerator-telemetry/1 command."""
    configured = os.environ.get("ORCHESTRATION_TELEMETRY_COMMAND", "")
    if configured:
        command = shlex.split(configured)
    else:
        default = Path(__file__).resolve().parents[3] / "llm_orchestration/scripts/accelerator_telemetry.py"
        command = [sys.executable, str(default)]
    if not command:
        raise ValueError("ORCHESTRATION_TELEMETRY_COMMAND must contain a command")
    try:
        result = subprocess.run([*command, "--selection", selection], capture_output=True,
                                text=True, timeout=15, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError("Orchestration telemetry unavailable") from exc
    receipt = json.loads(result.stdout)
    if receipt.get("schema") != "accelerator-telemetry/1" or not isinstance(receipt.get("devices"), list):
        raise RuntimeError("invalid Orchestration telemetry receipt")
    return receipt

SCHEMA = "gpu-qualification-plan/1"
PROMPT = ("Explain how a B-tree index works: search, insertion, deletion, "
          "storage locality, and failure cases. Give numbered details. ")


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def validate(plan: dict) -> None:
    if not isinstance(plan, dict) or plan.get("schema") != SCHEMA:
        raise ValueError("expected gpu-qualification-plan/1")
    devices = plan.get("devices")
    if not isinstance(devices, list) or not devices or any(not isinstance(d, str) for d in devices) or len(set(devices)) != len(devices):
        raise ValueError("devices must be unique vendor-qualified IDs")
    if any(not d.partition(":")[0] or not d.partition(":")[2] for d in devices):
        raise ValueError("devices must be vendor-qualified IDs")
    expected_caps = plan.get("expected_power_caps_w", {})
    if not isinstance(expected_caps, dict) or any(
            device_id not in devices or not isinstance(watts, (int, float)) or watts <= 0
            for device_id, watts in expected_caps.items()):
        raise ValueError("expected_power_caps_w must map selected device IDs to positive watts")
    cases = plan.get("cases")
    if not isinstance(cases, list) or not cases or len(cases) > 20:
        raise ValueError("cases must contain 1-20 phases")
    needs_endpoint = any(isinstance(c, dict) and c.get("kind") in
                         ("decode", "sustain", "cycle") for c in cases)
    targets = plan.get("targets", [])
    if not isinstance(targets, list) or len(targets) > 4 or (needs_endpoint and not targets):
        raise ValueError("LLM phases need 1-4 admitted local endpoints")
    assigned = []
    urls = []
    for target in targets:
        if not isinstance(target, dict):
            raise ValueError("each target must be an object")
        url = urlparse(target.get("url", ""))
        if url.scheme != "http" or url.hostname not in ("127.0.0.1", "localhost") or not url.port:
            raise ValueError("targets must use a local HTTP endpoint with an explicit port")
        ids = target.get("devices")
        if not isinstance(ids, list) or not ids or any(d not in devices for d in ids):
            raise ValueError("every target needs selected device IDs")
        assigned.extend(ids)
        urls.append(target["url"])
    if targets and (len(assigned) != len(set(assigned)) or set(assigned) != set(devices)):
        raise ValueError("each selected device must belong to exactly one target")
    if len(urls) != len(set(urls)):
        raise ValueError("target URLs must be distinct")
    limits = plan.get("limits")
    if not isinstance(limits, dict) or not isinstance(limits.get("max_temperature_c"), (int, float)):
        raise ValueError("limits.max_temperature_c is required")
    if not 40 <= limits["max_temperature_c"] <= 110:
        raise ValueError("temperature stop must be between 40 and 110 C")
    for key in ("max_junction_c", "max_memory_temperature_c"):
        ceiling = limits.get(key)
        if ceiling is not None and (not isinstance(ceiling, (int, float)) or not 40 <= ceiling <= 120):
            raise ValueError(f"{key} must be between 40 and 120 C")
    power = limits.get("max_power_w")
    if power is not None and (not isinstance(power, (int, float)) or power <= 0):
        raise ValueError("max_power_w must be positive")
    names = set()
    for case in cases:
        if not isinstance(case, dict):
            raise ValueError("each case must be an object")
        name = case.get("name")
        if not isinstance(name, str) or not name.isidentifier() or name in names:
            raise ValueError("case names must be unique identifiers")
        names.add(name)
        kind = case.get("kind")
        minimum_peak = case.get("min_peak_utilization_pct", 5)
        if type(minimum_peak) not in (int, float) or not 0 <= minimum_peak <= 100:
            raise ValueError("min_peak_utilization_pct must be 0-100")
        minimum_mean = case.get("min_mean_utilization_pct")
        if minimum_mean is not None and (type(minimum_mean) not in (int, float) or
                                         not 0 <= minimum_mean <= 100):
            raise ValueError("min_mean_utilization_pct must be 0-100")
        if kind not in ("idle", "decode", "sustain", "cycle", "external"):
            raise ValueError("unsupported case kind")
        if kind in ("idle", "sustain", "cycle", "external"):
            seconds = case.get("seconds")
            if type(seconds) not in (int, float) or not 1 <= seconds <= 7200:
                raise ValueError("phase seconds must be 1-7200")
        if kind == "external":
            occupied = case.get("require_occupied_vram_fraction")
            if occupied is not None and (type(occupied) not in (int, float) or not 0 < occupied < 1):
                raise ValueError("require_occupied_vram_fraction must be between 0 and 1")
            command = case.get("command")
            if (not isinstance(command, list) or not command or
                    any(not isinstance(v, str) or not v or "\x00" in v for v in command)):
                raise ValueError("external command must be a nonempty argv array")
            if len(devices) != 1 or case.get("bound_device") != devices[0]:
                raise ValueError("external command requires acknowledged single-card binding")
        if kind == "cycle":
            on = case.get("on_seconds")
            off = case.get("off_seconds")
            if type(on) not in (int, float) or not 1 <= on <= 300 or type(off) not in (int, float) or not 1 <= off <= 300:
                raise ValueError("cycle on/off seconds must be 1-300")
        if kind in ("decode", "sustain", "cycle"):
            minimum = case.get("min_prompt_tokens", 0)
            if type(minimum) is not int or minimum < 0:
                raise ValueError("min_prompt_tokens must be nonnegative")
            tokens = case.get("output_tokens")
            if type(tokens) is not int or not 32 <= tokens <= 1024:
                raise ValueError("output_tokens must be 32-1024")
            chars = case.get("prompt_chars", 512)
            if type(chars) is not int or not 100 <= chars <= 200000:
                raise ValueError("prompt_chars must be 100-200000")
            fraction = case.get("min_vram_fraction")
            if fraction is not None and (type(fraction) not in (int, float) or not 0 < fraction < 1):
                raise ValueError("min_vram_fraction must be between 0 and 1")
            if kind == "decode" and (type(case.get("repetitions")) is not int
                                      or not 1 <= case["repetitions"] <= 10):
                raise ValueError("decode repetitions must be 1-10")


def write_json(path: Path, value: dict) -> None:
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temp.replace(path)


def request_completion(target: dict, case: dict) -> dict:
    text = (PROMPT * (case.get("prompt_chars", 512) // len(PROMPT) + 1))[:case.get("prompt_chars", 512)]
    body = {"messages": [{"role": "user", "content": text}], "temperature": 0,
            "max_tokens": case["output_tokens"], "min_tokens": case["output_tokens"]}
    url = target["url"].rstrip("/") + "/v1/chat/completions"
    request = Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    start = time.monotonic()
    with urlopen(request, timeout=180) as response:
        result = json.load(response)
    wall = round(time.monotonic() - start, 3)
    usage, timings = result.get("usage", {}), result.get("timings", {})
    generated = usage.get("completion_tokens")
    if not isinstance(generated, int) or generated < case["output_tokens"] * 0.75:
        raise RuntimeError(f"incomplete load stimulus: {generated} generated tokens")
    prompt_tokens = usage.get("prompt_tokens")
    minimum = case.get("min_prompt_tokens", 0)
    if prompt_tokens is None or prompt_tokens < minimum:
        raise RuntimeError(f"prompt depth below requested minimum: {prompt_tokens} < {minimum}")
    return {"url": target["url"], "devices": target["devices"], "wall_s": wall,
            "prompt_tokens": prompt_tokens, "generated_tokens": generated,
            "decode_tok_s": timings.get("predicted_per_second"),
            "prefill_tok_s": timings.get("prompt_per_second"),
            "finish_reason": result.get("choices", [{}])[0].get("finish_reason")}


def limit_violations(device: dict, limits: dict) -> list[tuple[str, float, float]]:
    """Return the selected device sensors at or above their configured stops."""
    readings = [("temperature", device.get("temperature_c"), limits["max_temperature_c"]),
                ("power", device.get("power_w"), limits.get("max_power_w"))]
    temperatures = device.get("temperatures_c") or {}
    readings.extend((label, temperatures.get(label), limits.get(key)) for label, key in
                    (("junction", "max_junction_c"), ("mem", "max_memory_temperature_c")))
    return [(label, value, ceiling) for label, value, ceiling in readings
            if value is not None and ceiling is not None and value >= ceiling]


class Sampler:
    def __init__(self, devices: list[str], limits: dict, path: Path):
        self.devices, self.limits, self.path = devices, limits, path
        self.stop = threading.Event()
        self.ready = threading.Event()
        self.failure: str | None = None
        self.samples: list[dict] = []
        self.limit_events: list[dict] = []
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        pending: dict[tuple[str, str], dict] = {}
        with self.path.open("w") as stream:
            while not self.stop.is_set():
                try:
                    sample = snapshot(",".join(self.devices))
                    seen = {d["id"] for d in sample["devices"]}
                    if seen != set(self.devices):
                        raise RuntimeError(f"device identity changed: {sorted(seen)}")
                    if self.samples:
                        original = {d["id"]: d for d in self.samples[0]["devices"]}
                        for device in sample["devices"]:
                            previous = original[device["id"]].get("power_cap_w")
                            current = device.get("power_cap_w")
                            if previous is not None and current is not None and abs(current - previous) > 2:
                                raise RuntimeError(f"{device['id']} power cap changed during qualification")
                    self.samples.append(sample)
                    stream.write(json.dumps(sample) + "\n")
                    stream.flush()
                    readings = {}
                    observed_at = sample.get("observed_at", now())
                    for device in sample["devices"]:
                        device_readings = {"temperature": device.get("temperature_c"),
                                           "power": device.get("power_w")}
                        temperatures = device.get("temperatures_c") or {}
                        device_readings.update((label, temperatures.get(label))
                                               for label in ("junction", "mem"))
                        readings.update(((device["id"], label), value)
                                        for label, value in device_readings.items())
                        for label, value, ceiling in limit_violations(device, self.limits):
                            key = (device["id"], label)
                            if key not in pending:
                                event = {"device_id": device["id"], "sensor": label,
                                         "limit": ceiling, "first_value": value,
                                         "first_observed_at": observed_at,
                                         "status": "pending", "readings": []}
                                self.limit_events.append(event)
                                pending[key] = event
                            # A severe thermal reading stops immediately; waiting for
                            # more samples would add avoidable heat exposure.
                            if label != "power" and value >= ceiling + 5:
                                pending[key]["readings"].append({"at": observed_at, "value": value})
                                pending[key]["status"] = "severe"
                                raise RuntimeError(f"{device['id']} reached {label} stop: {value} C")
                    for key, event in list(pending.items()):
                        value = readings.get(key)
                        event["readings"].append({"at": observed_at, "value": value})
                        if len(event["readings"]) < 5:
                            continue
                        over = sum(row["value"] is not None and
                                   row["value"] >= event["limit"]
                                   for row in event["readings"])
                        event["over_limit_count"] = over
                        event["status"] = "confirmed" if over >= 4 else "unconfirmed"
                        event["finished_at"] = observed_at
                        del pending[key]
                        if over >= 4:
                            unit = "W" if key[1] == "power" else "C"
                            raise RuntimeError(f"{key[0]} reached {key[1]} stop: "
                                               f"{over}/5 readings >= {event['limit']} {unit}")
                    if not pending:
                        self.ready.set()
                except Exception as exc:
                    self.failure = str(exc)
                    self.stop.set()
                    self.ready.set()
                    return
                self.stop.wait(0.30 if pending else 1.0)

    def __enter__(self):
        if not self.thread.is_alive():
            self.thread.start()
        if not self.ready.wait(5):
            self.close()
            raise RuntimeError("telemetry did not start or complete initial limit window")
        if self.failure or not self.samples:
            self.close()
            raise RuntimeError(self.failure or "telemetry did not start")
        return self

    def close(self):
        self.stop.set()
        self.thread.join(timeout=15)

    def __exit__(self, *_):
        self.close()

    def envelope(self) -> list[dict]:
        result = []
        for device_id in self.devices:
            rows = [next(d for d in sample["devices"] if d["id"] == device_id)
                    for sample in self.samples]
            def values(key):
                return [row[key] for row in rows if row.get(key) is not None]
            powers, temps, busy, memory, clocks, memory_clocks = (values(k) for k in
                ("power_w", "temperature_c", "utilization_pct", "memory_used_bytes",
                 "clock_mhz", "memory_clock_mhz"))
            labeled = {}
            for row in rows:
                for label, value in (row.get("temperatures_c") or {}).items():
                    if value is not None:
                        labeled[label] = max(labeled.get(label, value), value)
            result.append({"device_id": device_id, "samples": len(rows),
                           "power_source": rows[0].get("power_source"),
                           "observed_power_cap_w": rows[0].get("power_cap_w"),
                           "peak_temperatures_c": labeled,
                           "mean_power_w": round(sum(powers) / len(powers), 2) if powers else None,
                           "peak_power_w": max(powers, default=None),
                           "peak_temperature_c": max(temps, default=None),
                           "mean_utilization_pct": round(sum(busy) / len(busy), 1) if busy else None,
                           "peak_utilization_pct": max(busy, default=None),
                           "peak_memory_used_bytes": max(memory, default=None),
                           "memory_total_bytes": rows[0].get("memory_total_bytes"),
                           "mean_clock_mhz": round(sum(clocks) / len(clocks), 1) if clocks else None,
                           "min_clock_mhz": min(clocks, default=None),
                           "peak_clock_mhz": max(clocks, default=None),
                           "mean_memory_clock_mhz": round(sum(memory_clocks) / len(memory_clocks), 1)
                           if memory_clocks else None})
        return result


def run_external(case: dict, sampler: "Sampler", directory: Path) -> dict:
    """Watch a selected-device native diagnostic; it must self-time and exit cleanly."""
    started = time.monotonic()
    deadline = started + case["seconds"]
    with (directory / "tool.log").open("w") as log:
        process = subprocess.Popen(case["command"], stdout=log, stderr=subprocess.STDOUT,
                                   start_new_session=True)
        try:
            while process.poll() is None and not sampler.failure:
                if time.monotonic() > deadline + 30:
                    raise RuntimeError("external diagnostic exceeded its deadline")
                time.sleep(0.2)
            if sampler.failure:
                raise RuntimeError(sampler.failure)
            elapsed = time.monotonic() - started
            if process.returncode != 0:
                raise RuntimeError(f"external diagnostic exited {process.returncode}")
            if elapsed < case["seconds"] - 2:
                raise RuntimeError(f"external diagnostic ended early after {elapsed:.1f} s")
            return {"command": case["command"], "exit_code": process.returncode,
                    "wall_s": round(elapsed, 2)}
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=5)


def run_case(plan: dict, case: dict, directory: Path) -> dict:
    started = now()
    results = []
    external_result = None
    error = None
    with Sampler(plan["devices"], plan["limits"], directory / "samples.jsonl") as sampler:
        try:
            occupied = case.get("require_occupied_vram_fraction")
            if occupied is not None:
                for device in sampler.samples[0]["devices"]:
                    used, total = device.get("memory_used_bytes"), device.get("memory_total_bytes")
                    if not total or used is None or used / total < occupied:
                        raise RuntimeError(f"{device['id']} lacks required occupied VRAM before diagnostic")
            if case["kind"] == "external":
                external_result = run_external(case, sampler, directory)
            elif case["kind"] == "idle":
                until = time.monotonic() + case["seconds"]
                while time.monotonic() < until and not sampler.failure:
                    time.sleep(min(0.2, max(0, until - time.monotonic())))
            else:
                until = time.monotonic() + case.get("seconds", 0)
                count = 0
                while not sampler.failure and (count < case.get("repetitions", 0)
                                               if case["kind"] == "decode"
                                               else count == 0 or time.monotonic() < until):
                    if case["kind"] == "cycle":
                        on_until = min(until, time.monotonic() + case["on_seconds"])
                    else:
                        on_until = until
                    while not sampler.failure and (case["kind"] != "cycle" or
                                                   time.monotonic() < on_until):
                        with ThreadPoolExecutor(max_workers=len(plan["targets"])) as pool:
                            futures = [pool.submit(request_completion, target, case)
                                       for target in plan["targets"]]
                            results.extend(f.result() for f in futures)
                        count += 1
                        if case["kind"] != "cycle":
                            break
                    if case["kind"] == "cycle":
                        rest_until = min(until, time.monotonic() + case["off_seconds"])
                        while time.monotonic() < rest_until and not sampler.failure:
                            time.sleep(min(0.2, rest_until - time.monotonic()))
        except Exception as exc:
            error = str(exc)
        if sampler.failure:
            error = sampler.failure
        envelope = sampler.envelope()
    if not error and case["kind"] != "idle":
        threshold = case.get("min_peak_utilization_pct", 5)
        inactive = [d["device_id"] for d in envelope
                    if (d["peak_utilization_pct"] or 0) < threshold]
        if inactive:
            error = f"selected devices did not reach {threshold}% utilization: {inactive}"
    if not error and case.get("min_mean_utilization_pct") is not None:
        threshold = case["min_mean_utilization_pct"]
        underloaded = [d["device_id"] for d in envelope
                       if d["mean_utilization_pct"] is None or
                       d["mean_utilization_pct"] < threshold]
        if underloaded:
            error = f"selected devices did not sustain {threshold}% mean utilization: {underloaded}"
    if not error and case.get("min_vram_fraction") is not None:
        for device in envelope:
            used, total = device["peak_memory_used_bytes"], device["memory_total_bytes"]
            if not total or used is None or used / total < case["min_vram_fraction"]:
                error = f"{device['device_id']} did not reach requested VRAM occupancy"
                break
    decode = [r["decode_tok_s"] for r in results if isinstance(r.get("decode_tok_s"), (int, float))]
    prefill = [r["prefill_tok_s"] for r in results if isinstance(r.get("prefill_tok_s"), (int, float))]
    segment = max(1, len(decode) // 10) if decode else 0
    early = sum(decode[:segment]) / segment if segment else None
    late = sum(decode[-segment:]) / segment if segment else None
    request_stats = {"count": len(results),
                     "generated_tokens": sum(r["generated_tokens"] for r in results),
                     "mean_decode_tok_s": round(sum(decode) / len(decode), 2) if decode else None,
                     "min_decode_tok_s": min(decode, default=None),
                     "early_mean_decode_tok_s": round(early, 2) if early is not None else None,
                     "late_mean_decode_tok_s": round(late, 2) if late is not None else None,
                     "late_vs_early_decode_pct": round(100 * (late / early - 1), 1)
                     if early and late is not None else None,
                     "max_decode_tok_s": max(decode, default=None),
                     "last_vs_first_decode_pct": round(100 * (decode[-1] / decode[0] - 1), 1)
                     if len(decode) > 1 and decode[0] else None,
                     "mean_prefill_tok_s": round(sum(prefill) / len(prefill), 2) if prefill else None}
    receipt = {"schema": "gpu-qualification-case/1", "name": case["name"],
               "kind": case["kind"], "started_at": started, "finished_at": now(),
               "status": "failed" if error else "passed", "error": error,
               "request_stats": request_stats, "requests": results,
               "external": external_result, "devices": envelope,
                "limit_events": sampler.limit_events}
    write_json(directory / "receipt.json", receipt)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--execute", action="store_true", help="send load to the admitted local endpoints")
    args = parser.parse_args()
    try:
        plan = json.loads(args.plan.read_text())
        validate(plan)
        if args.execute:
            args.output.mkdir(parents=True, exist_ok=False)
            write_json(args.output / "plan.json", plan)
            for case in plan["cases"]:
                if case["kind"] == "external" and shutil.which(case["command"][0]) is None:
                    write_json(args.output / "summary.json",
                               {"schema": "gpu-qualification-run/1", "status": "failed",
                                "stage": "preflight", "finished_at": now(),
                                "error": f"external diagnostic unavailable: {case['command'][0]}",
                                "cases": []})
                    raise RuntimeError(f"external diagnostic unavailable: {case['command'][0]}")
        try:
            observed = snapshot(",".join(plan["devices"]))
            if {d["id"] for d in observed["devices"]} != set(plan["devices"]):
                raise RuntimeError("selected device missing at preflight")
            for device in observed["devices"]:
                expected = plan.get("expected_power_caps_w", {}).get(device["id"])
                if expected is not None:
                    actual = device.get("power_cap_w")
                    if actual is None or abs(actual - expected) > max(2, expected * 0.02):
                        raise RuntimeError(f"{device['id']} power cap mismatch: expected {expected} W, observed {actual} W")
        except Exception as exc:
            if args.execute:
                write_json(args.output / "summary.json",
                           {"schema": "gpu-qualification-run/1", "status": "failed",
                            "stage": "preflight", "finished_at": now(), "error": str(exc), "cases": []})
            raise
        if not args.execute:
            print(json.dumps({"valid": True, "devices": plan["devices"],
                              "cases": [c["name"] for c in plan["cases"]],
                              "preflight": observed}, indent=2))
            return 0
        write_json(args.output / "preflight.json", observed)
        receipts = []
        for case in plan["cases"]:
            directory = args.output / case["name"]
            directory.mkdir()
            try:
                receipt = run_case(plan, case, directory)
            except Exception as exc:
                receipt = {"schema": "gpu-qualification-case/1", "name": case["name"],
                           "status": "failed", "error": str(exc), "finished_at": now()}
                write_json(directory / "receipt.json", receipt)
            receipts.append(receipt)
            write_json(args.output / "summary.json",
                       {"schema": "gpu-qualification-run/1", "finished_at": now(),
                        "status": "failed" if any(r["status"] == "failed" for r in receipts) else "running",
                        "cases": receipts})
            if receipt["status"] == "failed":
                break
        status = "failed" if any(r["status"] == "failed" for r in receipts) else "passed"
        write_json(args.output / "summary.json",
                   {"schema": "gpu-qualification-run/1", "finished_at": now(),
                    "status": status, "cases": receipts})
        print(json.dumps({"status": status, "output": str(args.output)}))
        return 0 if status == "passed" else 1
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(2, f"qualification setup failed: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
