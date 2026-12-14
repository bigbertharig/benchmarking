"""Coordinate a short, guarded capacity measurement. No inference."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime
import json
from pathlib import Path
import shlex
import subprocess as sp
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from probe import NODES, ROOT, idle, reserve_workers


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def main(layout, folder):
    nodes = [15, 11, 12, 13, 14, 16, 10]
    if len(layout["parts"]) == 8:
        nodes.append(17)
    if len(layout["parts"]) != len(nodes):
        raise ValueError("requires seven or eight participants")
    peers = {f"worker-{n}": NODES[f"worker-{n}"] for n in nodes}
    src = Path(__file__).with_name("read_shard.py").read_text()
    procs = {}
    report = dict(start=now(), exit_code=1, workers={})
    folder.mkdir(exist_ok=False)

    def read(name, event):
        for line in procs[name].stdout:
            row = json.loads(line)
            with (folder / (name + ".jsonl")).open("a") as h:
                print(line.strip(), file=h)
            if row["event"] == "start":
                report["workers"][name]["start"] = row
            if row["event"] == event:
                return row
        raise RuntimeError(name + " exited before " + event)

    def collect(event):
        futures = {pool.submit(read, name, event): name for name in peers}
        for task in as_completed(futures):
            name = futures[task]
            row = task.result()
            report["workers"][name][event] = row
            print(now(), name, event, row, flush=True)

    try:
        with reserve_workers(ROOT, peers), ThreadPoolExecutor(max_workers=len(nodes)) as pool:
            list(pool.map(idle, peers.values()))
            try:
                for (name, ip), part in zip(peers.items(), layout["parts"]):
                    cfg = dict(part, host=name, file=layout["file"], size=layout["size"],
                               headroom_mib=256 if len(nodes) == 8 else 384)
                    report["workers"][name] = dict(plan=part)
                    cmd = shlex.join(["timeout", "1200", "python3", "-B", "-u", "-c", src, json.dumps(cfg)])
                    with (folder / (name + ".stderr")).open("w") as err:
                        procs[name] = sp.Popen(
                            ["ssh", "-T", "-o", "StrictHostKeyChecking=yes", "-o", "BatchMode=yes",
                             "-o", "ConnectTimeout=6", ip, cmd],
                            text=True, stdin=sp.PIPE, stdout=sp.PIPE, stderr=err)
                collect("ready")
                report["barrier_at"] = now()
                for p in procs.values():
                    print("measure", file=p.stdin, flush=True)
                collect("resident")
                for p in procs.values():
                    print("done", file=p.stdin, flush=True)
                collect("closed")
                for name, p in procs.items():
                    if p.wait(timeout=12) != 0:
                        raise RuntimeError(name + " SSH failure")
                    r = report["workers"][name]["resident"]
                    if r["present"] != r["pages"] or r["process_swap"] != 0:
                        raise RuntimeError(name + " residency failed")
            finally:
                for p in procs.values():
                    try:
                        p.stdin.close()
                    except BrokenPipeError:
                        pass
                for p in procs.values():
                    try:
                        p.wait(timeout=30)
                    except sp.TimeoutExpired:
                        p.kill()
                        p.wait()
        report["exit_code"] = 0
    except BaseException as exc:
        report["error"] = str(exc)
        raise
    finally:
        report["finished"] = now()
        (folder / "receipt.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main(json.loads(Path(sys.argv[1]).read_text()), Path(sys.argv[2]))
