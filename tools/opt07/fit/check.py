"""Check per-worker native tensor CRCs against direct reads of the controller archive."""
import json
from pathlib import Path
import sys
import zlib


def checks(layout):
    digests=[]
    with Path(layout["file"]).open("rb") as f:
        for part in layout["parts"]:
            crc=0
            for a,b in part["ranges"]:
                f.seek(a)
                while a<b:
                    chunk=f.read(min(2**20,b-a))
                    if not chunk:
                        raise ValueError("short file")
                    a+=len(chunk)
                    crc=zlib.crc32(chunk,crc)
            digests.append(crc)
            print(part["rank"],crc,flush=True)
    return digests


def verify(data, digests, report):
    parts = data["parts"]
    workers = report["workers"]
    if report["exit_code"] != 0 or not report.get("barrier_at"):
        raise ValueError("unsuccessful load or missing barrier")
    if len(digests) != len(parts) or len(workers) != len(parts):
        raise ValueError("wrong number of participants or checksums")
    ranks = set()
    for host, info in workers.items():
        part = info["plan"]
        i = part["rank"]
        r = info["resident"]
        if i in ranks or not 0 <= i < len(parts) or part != parts[i]:
            raise ValueError(f"{host} invalid rank or layout")
        ranks.add(i)
        if info["ready"]["crc"] != digests[i] or info["ready"]["loaded"] != part["weights"]:
            raise ValueError(f"{host} incorrect model data")
        if r["pages"] <= 0 or r["present"] != r["pages"] or r["process_swap"] != 0:
            raise ValueError(f"{host} residency failed")
        if info["closed"]["event"] != "closed":
            raise ValueError(f"{host} missing close")
    if sum(p["weights"] for p in parts) != data["weights"]:
        raise ValueError("weight count mismatch")


if __name__ == "__main__":
    layout, dest = map(Path, sys.argv[1:3])
    data = json.loads(layout.read_text())
    if len(sys.argv) == 3:
        dest.write_text(json.dumps(checks(data)) + "\n")
    else:
        digests = json.loads(dest.read_text())
        report = json.loads(Path(sys.argv[3]).read_text())
        verify(data, digests, report)
        for host, info in report["workers"].items():
            r = info["resident"]
            print(host, "rank", info["plan"]["rank"], "MiB", round(info["plan"]["need"]/2**20, 1),
                  "available minimum MiB", round(r["min_available"]/2**20, 1),
                  "peak C", r["peak"], "system swap change MiB", round((info["start"]["swap"]-r["swap"])/2**20, 2))
        print("verified", len(data["parts"]), "ranks", data["weights"], "weight bytes")
