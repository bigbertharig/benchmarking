"""Run on the ARM controller with gateway tools and src on PYTHONPATH."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from run_analyzer_swarm import read_cpu_temperature, reserve_workers

LIMIT = 1e-5
ROOT = Path("/media/bryan/shared")
NODES = {f"worker-{n}": f"10.0.0.{n}" for n in range(10, 18)}
PAIR = [NODES[name] for name in ("worker-16", "worker-13")]


def remote(host, cmd, data=b""):
    return subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
                           "-o", "ConnectTimeout=5", host, cmd], input=data,
                          stdout=subprocess.PIPE, timeout=20, check=True).stdout


def idle(host):
    remote(host, "if pgrep -f '[p]ython3.*repo_analyzer.swarm_worker' >/dev/null; then exit 1; fi")


def main(folder, report):
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / "expert"
        src = Path(__file__).with_name("expert.c")
        flags = ["-O3", "-mcpu=cortex-a53", "-fno-tree-vectorize", "-Wall", "-Wextra", "-Werror"]
        subprocess.run(["gcc", *flags, str(src), "-lm", "-o", str(binary)], check=True)
        data = binary.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    report.update(flags=flags, binary_sha256=digest, source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
                  absolute_error_limit=LIMIT, pair=PAIR, nodes_reserved=list(NODES), runs={})

    def probe(host, rank, size, scalar):
        temp = read_cpu_temperature(host)
        if not 0 <= temp <= 65:
            raise RuntimeError(f"temperature admission failed on {host} {temp}")
        cmd = f"""set -eu
umask 077
file=$(mktemp /tmp/expert.XXXXXXXX)
trap 'rm -f -- "$file"' EXIT
cat > "$file"
echo '{digest}  '"$file" | sha256sum -c --status -
chmod 700 "$file"
timeout 3 "$file" {rank} {size} {scalar}
"""
        result = json.loads(remote(host, cmd, data))
        result.update(rank=rank, host=host, before_c=temp, after_c=read_cpu_temperature(host))
        if not 0 <= result["after_c"] < 80:
            raise RuntimeError("thermal stop")
        if len(result["y"]) != 1024 or not all(map(math.isfinite, result["y"])):
            raise ValueError("invalid output")
        return result

    with reserve_workers(ROOT, NODES), ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(idle, NODES.values()))
        for name, size, scalar in [("reference", 1, 1), ("neon", 1, 0), ("split", 2, 0)]:
            start = time.monotonic()
            jobs = [pool.submit(probe, PAIR[i], i, size, scalar) for i in range(size)]
            rows = [j.result() for j in jobs]
            output = [math.fsum(col) for col in zip(*(r["y"] for r in rows))]
            if name == "reference":
                reference = output
                if max(map(abs, reference)) < 1e-3:
                    raise ValueError("degenerate input")
            error = max(abs(x-y) for x, y in zip(reference, output))
            (folder / f"{name}.json").write_text(json.dumps(rows))
            for row in rows:
                del row["y"]
            report["runs"][name] = dict(parts=rows, max_absolute_error=error,
                                         harness_s=time.monotonic()-start)
            print(name, "max error", error, flush=True)
            if not math.isfinite(error) or error > LIMIT:
                raise ValueError("numerical gate failed")


if __name__ == "__main__":
    dest = Path(sys.argv[1])
    dest.mkdir(exist_ok=False)
    record = dict(started=datetime.now(timezone.utc).isoformat(), exit_code=1)
    try:
        main(dest, record)
        record["exit_code"] = 0
    finally:
        record["finished"] = datetime.now(timezone.utc).isoformat()
        (dest / "receipt.json").write_text(json.dumps(record, indent=2) + "\n")
