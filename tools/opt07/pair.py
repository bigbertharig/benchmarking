"""Direct two-rank CPU transport screen on reserved workers, using synthetic inputs."""
import hashlib
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from probe import NODES, ROOT, idle, read_cpu_temperature, reserve_workers

# A screening target for 32 layers with two reductions each and 10 tokens/s.
# Reserve half the 100 ms token time for communication.
BUDGET_US = 50000 / 64
LIMIT = {32: 1e-6, 16: 0.0003, 4: 0.072}


def launch(host, peer, data, port):
    digest = hashlib.sha256(data).hexdigest()
    command = f"""set -eu
umask 077
file=$(mktemp /tmp/opt07.XXXXXXXX)
trap 'rm -f -- "$file"' EXIT
cat > "$file"
echo '{digest}  '"$file" | sha256sum -c --status -
chmod 700 "$file"
timeout 25 "$file" {host} {peer} {port}
"""
    p = sp.Popen(["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
                  "-o", "ConnectTimeout=5", host, command], stdin=sp.PIPE, stdout=sp.PIPE)
    p.stdin.write(data)
    p.stdin.close()
    return p


def pair(hosts, data, dest):
    deadline = time.monotonic() + 120
    while True:
        temps = [read_cpu_temperature(h) for h in hosts]
        if min(temps) < 0 or max(temps) >= 80 or time.monotonic() >= deadline:
            raise RuntimeError(f"startup temperatures {temps}")
        if max(temps) <= 65:
            break
        print("cooling", temps, flush=True)
        time.sleep(6)
    procs = []
    try:
        first, second = hosts
        server = launch(first, second, data, 0)
        procs.append(server)
        port = int(server.stdout.readline())
        if not 1024 <= port <= 65535:
            raise ValueError(port)
        procs.append(launch(second, first, data, port))
        results = []
        for h, p in zip(hosts, procs):
            raw = p.stdout.read()
            (dest / (h + ".jsonl")).write_bytes(raw)
            if p.wait(timeout=10):
                raise RuntimeError(h)
            results.append([json.loads(line) for line in raw.splitlines()])
        end = [read_cpu_temperature(h) for h in hosts]
        if not all(0 <= t < 80 for t in end):
            raise RuntimeError(f"end temperatures {end}")
        expected = {(w,r,b) for w in (1024,2048) for r in (1,8) for b in LIMIT}
        for records in results:
            if len(records)!=12 or {(x['width'],x['rows'],x['bits']) for x in records} != expected:
                raise ValueError("incomplete sweep")
            for x in records:
                if len(x['us'])!=100 or not 0 <= x['error'] <= LIMIT[x['bits']]:
                    raise ValueError("bad samples or error above wire tolerance")
        summary=[]
        for x in results[0]:
            times=sorted(x.pop("us"))
            x.update(p50=times[49], p95=times[94], p99=times[98],
                     decode_budget_pass=times[94] <= BUDGET_US if x['rows']==1 else None)
            summary.append(x)
        return dict(hosts=hosts, temperatures=[temps,end], initiator=summary)
    finally:
        for p in procs:
            if p.poll() is None:
                p.terminate()
                p.wait(timeout=5)


def main(dest, report):
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp)/"pair"
        sp.run(["gcc","-O3","-mcpu=cortex-a53","-Wall","-Wextra","-Werror",
                str(Path(__file__).with_name("pair.c")),"-lm","-o",str(binary)],check=True)
        data=binary.read_bytes()
    report.update(sha256=hashlib.sha256(data).hexdigest(), limit=LIMIT, budget_us=BUDGET_US, cases=[])
    with reserve_workers(ROOT,NODES), ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(idle,NODES.values()))
        for index, peer in enumerate((13,10,13)):
            case=dest / str(index)
            case.mkdir()
            entry=pair([NODES['worker-16'],NODES[f'worker-{peer}']],data,case)
            report['cases'].append(entry)
            print(peer, entry['temperatures'], [(r['bits'],r['p95']) for r in entry['initiator']
                    if r['width']==2048 and r['rows']==1],flush=True)


if __name__ == "__main__":
    dest=Path(sys.argv[1])
    dest.mkdir(exist_ok=False)
    record=dict(started=datetime.now(timezone.utc).isoformat(),exit_code=1)
    try:
        main(dest,record)
        record['exit_code']=0
    finally:
        record['finished']=datetime.now(timezone.utc).isoformat()
        (dest/'receipt.json').write_text(json.dumps(record,indent=2)+"\n")
