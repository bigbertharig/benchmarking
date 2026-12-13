"""python3 power.py NAME DIR. Run on the GPU host in a fresh result directory."""
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


def run(*args, timeout=2):
    try:
        p = subprocess.run(args, text=True, capture_output=True, timeout=timeout)
        return p.stdout.strip() if p.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return None


def number(value, scale=1):
    try:
        return float(value) / scale
    except (TypeError, ValueError):
        return None


def sample():
    devices = {}
    raw = run("nvidia-smi", "--query-gpu=uuid,power.draw,memory.used,temperature.gpu",
              "--format=csv,noheader,nounits")
    for row in (raw or "").splitlines():
        fields = [s.strip() for s in row.split(",")]
        if len(fields) == 4 and fields[0].startswith("GPU-"):
            uuid, watts, used, temp = fields
            devices[uuid] = dict(w=number(watts), used_mib=number(used), core_c=number(temp))
    for card in ("card6", "card7"):
        base = Path("/sys/class/drm") / card / "device"
        if read(base / "vendor") != "0x1002":
            continue
        d = devices[card] = dict(pci=base.resolve().name, w=None, core_c=None,
                                  used_mib=number(read(base / "mem_info_vram_used"), 2**20))
        for hw in base.glob("hwmon/hwmon*"):
            if read(hw / "name") != "amdgpu":
                continue
            d["w"] = number(read(hw / "power1_average") or read(hw / "power1_input"), 1e6)
            for f in hw.glob("temp*_input"):
                label = read(hw / f.name.replace("_input", "_label")) or f.name
                if label.lower() == "edge" or f.name == "temp1_input":
                    label = "core"
                d[label.lower() + "_c"] = number(read(f), 1000)
    ram = re.search(r"MemAvailable:\s+(\d+)", read(Path("/proc/meminfo")) or "")
    return dict(utc=datetime.now(timezone.utc).isoformat(), devices=devices,
                available_mib=number(ram[1], 1024) if ram else None)


def hazards(row):
    if row["available_mib"] is not None and row["available_mib"] <= 4096:
        yield "low RAM"
    for key, d in row["devices"].items():
        for field, value in d.items():
            if field.endswith("_c") and value is not None:
                if value >= (100 if "junction" in field or "hotspot" in field else 85):
                    yield key + " " + field


def update(summary, row, previous):
    summary["samples"] += 1
    ram = row["available_mib"]
    if ram is not None:
        summary["min_available_mib"] = min(ram, summary.get("min_available_mib", ram))
    for key, d in row["devices"].items():
        stats = summary["devices"].setdefault(key, dict(energy_wh=None, integrated_s=0))
        for field, value in d.items():
            if value is not None and field != "pci":
                peak = "peak_" + field
                stats[peak] = max(value, stats.get(peak, value))
        if previous:
            old = previous["devices"].get(key, {}).get("w")
            dt = row["elapsed_s"] - previous["elapsed_s"]
            if old is not None and d["w"] is not None and 0 < dt <= 5:
                stats["energy_wh"] = (stats["energy_wh"] or 0) + dt * (old + d["w"]) / 7200
                stats["integrated_s"] += dt


def monitor(name, directory):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", name):
        raise ValueError("invalid Docker name")
    directory.mkdir(parents=True, exist_ok=True)
    stop = directory / "STOP"
    summary = dict(name=name, samples=0, devices={}, status="interrupted")
    start = time.monotonic()
    cid = previous = None
    streak = {}
    failures = 0
    with (directory / "power.jsonl").open("x", buffering=1) as log:
        try:
            while True:
                tick = time.monotonic()
                state = run("docker", "container", "inspect", "--format",
                            "{{.Name}} {{.Id}} {{.State.Running}}", cid or name)
                fields = (state or "").split()
                if not (len(fields) == 3 and fields[0] == "/" + name and
                        re.fullmatch("[a-f0-9]{64}", fields[1]) and fields[2] == "true"
                        and (cid is None or cid == fields[1])):
                    if cid:
                        if state or failures >= 2:
                            summary["status"] = "exited" if state else "removed_or_inspect_failed"
                            return 0 if state or run("docker", "info", "--format", "{{.ID}}") else 2
                        failures += 1
                    elif time.monotonic() - start >= 120:
                        summary["status"] = "startup_timeout"
                        return 2
                    time.sleep(0.5)
                    continue
                failures = 0
                if cid is None:
                    cid = summary["container_id"] = fields[1]
                    attached = time.monotonic()
                row = sample()
                row["elapsed_s"] = round(time.monotonic() - attached, 4)
                streak = {h: streak.get(h, 0) + 1 for h in hazards(row)}
                row["warnings"] = list(streak)
                print(json.dumps(row), file=log)
                update(summary, row, previous)
                previous = row
                sustained = [h for h, count in streak.items() if count >= 3]
                if sustained:
                    summary["reason"] = sustained
                    stop.write_text(json.dumps(dict(name=name, id=cid, reason=sustained)))
                    stopped = run("docker", "stop", "--time", "5", cid, timeout=15)
                    summary["status"] = "stopped" if stopped else "stop_failed"
                    return 3 if stopped else 4
                time.sleep(max(0, 1.5 - (time.monotonic() - tick)))
        finally:
            summary["wall_s"] = round(time.monotonic() - start, 3)
            summary["sampled_gpu_wh"] = sum(d["energy_wh"] for d in summary["devices"].values()
                                             if d["energy_wh"] is not None) if any(
                d["energy_wh"] is not None for d in summary["devices"].values()) else None
            (directory / "power.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    raise SystemExit(monitor(sys.argv[1], Path(sys.argv[2])))
