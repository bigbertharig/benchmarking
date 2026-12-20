#!/usr/bin/env python3
"""Sustained decode workload; accelerator telemetry comes from Orchestration.

usage: runtime_char.py <model-id> <port> <device-id[,device-id...]> <load_s> <load_source> <out.json> [k=v runtime facts...]
ORCHESTRATION_TELEMETRY_COMMAND may override the sibling repository command.
"""
from __future__ import annotations

import json
import os
import pathlib
import shlex
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import datetime

model, port, selection, load_s, load_source, out = sys.argv[1:7]
facts = dict(a.split("=", 1) for a in sys.argv[7:])
PROMPT = ("Write a detailed technical explanation of how a B-tree index works in a relational database: "
          "node structure, search, insertion with node splits, deletion with merges, and why it suits disk "
          "storage. Use numbered sections and keep going until every part is covered thoroughly.")
shared_default = pathlib.Path(__file__).resolve().parents[3] / "llm_orchestration/scripts/accelerator_telemetry.py"
installed_default = pathlib.Path.home() / "llm_orchestration/scripts/accelerator_telemetry.py"
default = next((candidate for candidate in (shared_default, installed_default) if candidate.exists()), shared_default)
command = shlex.split(os.environ.get("ORCHESTRATION_TELEMETRY_COMMAND", "")) or [sys.executable, str(default)]
samples: list[dict] = []
errors: list[str] = []
stop, first = threading.Event(), threading.Event()


def sample() -> None:
    while not stop.is_set():
        try:
            result = subprocess.run([*command, "--selection", selection], capture_output=True,
                                    text=True, timeout=15, check=True)
            receipt = json.loads(result.stdout)
            if receipt.get("schema") != "accelerator-telemetry/1" or not receipt.get("devices"):
                raise RuntimeError("invalid accelerator telemetry receipt")
            samples.append({"at": time.time(), "devices": receipt["devices"]})
        except (OSError, subprocess.SubprocessError, ValueError, RuntimeError) as exc:
            errors.append(str(exc))
            first.set()
            return
        first.set()
        stop.wait(1.0)


def aggregate(values: list[float | None], ndigits: int = 1) -> float | None:
    present = [v for v in values if v is not None]
    return round(sum(present) / len(present), ndigits) if present else None


thread = threading.Thread(target=sample, daemon=True)
thread.start()
try:
    if not first.wait(20):
        raise RuntimeError("Orchestration telemetry did not return an initial sample")
    if errors:
        raise RuntimeError(f"Orchestration telemetry failed: {errors[0]}")
    body = {"messages": [{"role": "user", "content": PROMPT}], "temperature": 0, "max_tokens": 768,
            "min_tokens": 512, "ignore_eos": False}
    t0 = time.time()
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    resp = json.load(urllib.request.urlopen(req, timeout=900))
    wall = time.time() - t0
finally:
    stop.set()
    thread.join(timeout=20)
if errors:
    raise RuntimeError(f"Orchestration telemetry failed: {errors[0]}")

timings, usage = resp.get("timings", {}), resp.get("usage", {})
identities = [d["id"] for d in samples[0]["devices"]]
if any([d["id"] for d in row["devices"]] != identities for row in samples):
    raise RuntimeError("accelerator identity changed during the benchmark")
per_device = []
for position, device_id in enumerate(identities):
    readings = [row["devices"][position] for row in samples]
    busy = [d for d in readings if (d.get("utilization_pct") or 0) > 0] or readings
    powers = [d.get("power_w") for d in busy]
    observed_powers = [d["power_w"] for d in readings if d.get("power_w") is not None]
    temperatures = [d["temperature_c"] for d in readings if d.get("temperature_c") is not None]
    per_device.append({
        "device_id": device_id, "vendor": readings[0]["vendor"], "gpu": readings[0].get("legacy_index"),
        "pci_bus": readings[0].get("pci_bus"), "power_source": readings[0].get("power_source"),
        "samples": len(readings),
        "avg_power_w": aggregate(powers),
        "peak_power_w": max(observed_powers) if observed_powers else None,
        "peak_temperature_c": max(temperatures) if temperatures else None,
        "avg_utilization_pct": aggregate([d.get("utilization_pct") for d in busy]),
        "avg_sm_clock_mhz": aggregate([d.get("clock_mhz") for d in busy], 0),
        "memory_total_bytes": readings[0].get("memory_total_bytes"),
        "peak_memory_used_bytes": max((d["memory_used_bytes"] for d in readings
                                      if d.get("memory_used_bytes") is not None), default=None),
    })
powers = [d["avg_power_w"] for d in per_device]
combined = round(sum(powers), 1) if all(p is not None for p in powers) else None
record = {
    "schema_version": 1,
    "experiment_id": out.rsplit("/", 1)[-1].removesuffix(".json"),
    "recorded_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    "purpose": "NEW_MODEL_INTEGRATION Phase 3.5 runtime characterization (first load, sustained decode, accelerator envelope).",
    "kind": "runtime_characterization", "quality_ledger": False,
    "methodology": {"id": "llama-server/sustained-decode-envelope", "version": "2.0.0",
                    "sampling_interval_seconds": 1, "telemetry_schema": "accelerator-telemetry/1"},
    "model": model, "runtime": facts,
    "first_load": {"seconds": float(load_s), "source": load_source},
    "decode": {"completion_tokens": usage.get("completion_tokens"),
               "prompt_tokens": usage.get("prompt_tokens"),
               "generation_tokens_per_second": round(timings.get("predicted_per_second", 0), 2),
               "prompt_tokens_per_second": round(timings.get("prompt_per_second", 0), 2),
               "wall_seconds": round(wall, 1),
               "finish_reason": resp["choices"][0].get("finish_reason")},
    "gpu_envelope": per_device, "combined_avg_gpu_power_w": combined,
    "decode_energy_wh": round(combined * wall / 3600, 3) if combined is not None else None,
}
pathlib.Path(out).write_text(json.dumps(record, indent=2) + "\n")
subprocess.run([sys.executable, str(pathlib.Path(__file__).resolve().parents[1] /
                                    "active/build_runtime_reference.py")], check=False)
print(json.dumps({k: record[k] for k in ("first_load", "decode", "gpu_envelope",
                                       "combined_avg_gpu_power_w", "decode_energy_wh")}, indent=1))
