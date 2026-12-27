"""One short-lived rank. The controller sends start/stop commands via the SSH pipe."""
from pathlib import Path
import hashlib, json, os, resource, shutil, subprocess, sys, tempfile, time

cfg=json.loads(sys.argv[1])
rank=cfg["rank"]
import runpy
thermal=runpy.run_path('/usr/local/sbin/bertha-thermal')
thermal_read=thermal['monitor']()
start=time.monotonic()
trace=[]
def sample():
    state=thermal_read()
    cpu,gpu=state['cpu'],state['gpu']
    trace.append([round(time.monotonic()-start,3),cpu,gpu])
    return max(cpu,gpu)

def guarded(cmd,seconds):
    with subprocess.Popen(cmd,stdout=subprocess.PIPE,text=True) as proc:
        deadline=time.monotonic()+seconds
        try:
            while proc.poll() is None:
                sample()
                if time.monotonic()>deadline:
                    raise TimeoutError(cmd[0])
                time.sleep(.1)
            output=proc.stdout.read()
            if proc.returncode: raise RuntimeError((cmd[0],proc.returncode))
            return output
        finally:
            if proc.poll() is None:
                proc.kill()

# One local limiter per trial, automatically restored on pipe close or signal.
from contextlib import contextmanager
import select
policy=Path('/sys/devices/system/cpu/cpufreq/policy0')

ceiling=thermal['lease']

def residency():
    return dict(tuple(map(int,line.split())) for line in (policy/'stats/time_in_state').read_text().splitlines())

def measured(cmd):
    rows=[]
    initial=len(trace)
    deadline=time.monotonic()+35
    with subprocess.Popen(cmd,stdout=subprocess.PIPE,bufsize=0) as proc:
        try:
            while len(rows)<cfg['tokens']:
                sample()
                if time.monotonic()>deadline:raise TimeoutError('decoder')
                if not select.select([proc.stdout],[],[],.08)[0]:continue
                line=proc.stdout.readline()
                if not line:raise RuntimeError('missing token')
                if not rows:first=residency()
                rows.append(json.loads(line))
            last=residency()
            if proc.wait(timeout=4):raise RuntimeError('decoder error')
        finally:
            if proc.poll() is None:proc.kill()
    delta={k:last[k]-v for k,v in first.items()}
    ticks=sum(delta.values())
    if ticks<=0 or min(delta.values())<0:raise RuntimeError('clock sample missing')
    return rows,dict(ticks=delta,mean_mhz=sum(k*v for k,v in delta.items())/ticks/1000,
                     peak=max(max(r[1:]) for r in trace[initial:]))

def emit(**data):
    print(json.dumps(data),flush=True)

with tempfile.TemporaryDirectory(prefix="ring-",dir="/tmp") as td:
    try:
        if os.uname().nodename != cfg["name"]: raise RuntimeError("identity")
        if shutil.disk_usage(td).free < cfg["size"]+64000000: raise RuntimeError("storage")
        deadline=time.monotonic()+45
        while sample()>58:
            if time.monotonic()>deadline: raise TimeoutError("warm start")
            time.sleep(1)
        # Bound heat during large-shard transfer only. Restore before any timed run.
        with ceiling(816 if cfg.get("clocks") and cfg["size"]>300*2**20 else 0):
            for name,path,digest in cfg["files"]:
                dst=Path(td)/name
                # Pace cold NFS reads as well as hashing. Use a child so the parent
                # keeps sampling both thermal zones even during a blocked NFS read.
                copy = """import sys,time
with open(sys.argv[1],"rb") as src, open(sys.argv[2],"xb") as dst:
    while chunk:=src.read(2**20):
        dst.write(chunk)
        time.sleep(.055)
"""
                guarded(["python3","-I","-B","-c",copy,path,str(dst)],210)
                # Limit sustained checksum load on passively cooled boards.
                sha=hashlib.sha256()
                deadline=time.monotonic()+65
                with dst.open("rb") as stream:
                    while data:=stream.read(2**20):
                        while sample()>63:
                            if time.monotonic()>deadline: raise TimeoutError("hash cooldown")
                            time.sleep(.2)
                        sha.update(data)
                        time.sleep(.018)
                if sha.hexdigest()!=digest: raise RuntimeError("digest")
        exe=Path(td)/"runner"
        exe.chmod(0o700)
        interface=subprocess.check_output(["ip","route","show","default"],text=True).split()[4]
        net=Path("/sys/class/net")/interface
        def counters():
            return [int((net/"statistics"/f).read_text()) for f in ["rx_bytes","tx_bytes","rx_errors","tx_errors"]]
        speed=int((net/"speed").read_text())
        if speed <= 0 or (cfg["speed"] and speed!=cfg["speed"]): raise RuntimeError(("link",speed))
        emit(event="staged",rank=rank,speed=speed,seconds=time.monotonic()-start)
        for i in range(cfg["runs"]):
            if sys.stdin.readline().strip()!="arm": raise RuntimeError("cancelled")
            deadline=time.monotonic()+60
            # Do not treat a short dip in temperature as recovery between trials.
            for _ in range(25):
                sample()
                time.sleep(.2)
            stable=0
            while stable<10:
                stable=stable+1 if sample()<=56 else 0
                if time.monotonic()>deadline: raise TimeoutError("cooldown")
                time.sleep(.2)
            emit(event="armed",rank=rank,temp=trace[-1])
            if sys.stdin.readline().strip()!="go": raise RuntimeError("cancelled")
            if sample()>65: raise RuntimeError("warm")
            before=counters()
            peers=",".join(f"{ip}:{cfg['port']+i}" for ip in cfg["ips"])
            cmd=[str(exe),str(Path(td)/"weights"),peers,cfg["wire"],cfg["prompt"],str(cfg["tokens"])]
            metrics={}
            if cfg.get('clocks'):
                with ceiling(cfg['clocks'][i]):
                    rows,metrics=measured(cmd)
            else:
                rows=list(map(json.loads,guarded(cmd,25).splitlines()))
            if len(rows)!=cfg["tokens"] or any(x["rank"]!=rank for x in rows): raise ValueError(rows)
            if int((net/"speed").read_text())!=speed: raise ValueError("link changed")
            emit(event="result",index=i,rows=rows,rank=rank,clock=metrics,peak_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                 counters_delta=[b-a for a,b in zip(before,counters())])
    finally:
        emit(event="trace",samples=trace)
