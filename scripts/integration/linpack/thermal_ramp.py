"""Orange Pi Prime thermal endurance test. Run on the Pi controller via SSH.
Usage: python3 thermal_ramp.py 900 10 11 12 13 14 15 16 17 > fresh.jsonl
Only the benchmark processes are stopped. No kernel trip points are changed.
"""
import base64, concurrent.futures, ctypes, hashlib, json, os
import signal, statistics, subprocess as sp, sys, tempfile, threading, time
from pathlib import Path

DIGEST = "8747f638b682bcc1666f8bdb5541bfb11c8e8be6bd39ecda475a16ff5e41825f"
ITER = 60000
def client():
    import runpy
    return runpy.run_path("/usr/local/sbin/bertha-thermal")

def emit(**row):
    print(json.dumps(row),flush=True)

def child_guard():
    # Stop the load if the local sampling process dies.
    parent = os.getppid()
    if ctypes.CDLL(None).prctl(1,signal.SIGKILL,0,0,0) or parent==1 or parent!=os.getppid():
        os._exit(125)

def launch():
    return sp.Popen(["./coremark","0","0","0x66",str(ITER),"7","1","2000"],
                    stdout=sp.PIPE,stderr=sp.STDOUT,text=True,preexec_fn=child_guard)

def interrupt(*args):
    raise InterruptedError("worker interrupted")

def worker(node, duration, binary):
    if os.uname().nodename != f"worker-{node}" or node not in range(10,255):
        raise RuntimeError("Unexpected host")
    if hashlib.sha256(binary).hexdigest()!=DIGEST:
        raise RuntimeError("CoreMark digest mismatch")
    if sp.check_output(["findmnt","-no","FSTYPE","/tmp"]).strip()!=b"tmpfs":
        raise RuntimeError("RAM staging unavailable")
    if sp.run(["pgrep","-x","coremark"],stdout=sp.DEVNULL).returncode!=1:
        raise RuntimeError("Already running")
    api=client()
    read=api["monitor"]()
    cfg=api["load_policy"]()
    for sig in (signal.SIGHUP,signal.SIGTERM):
        signal.signal(sig,interrupt)
    with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
        os.chdir(tmp)
        Path("coremark").write_bytes(binary)
        os.chmod("coremark",0o700)
        time.sleep(4)
        initial=read()
        c,g=initial["cpu"],initial["gpu"]
        if max(c,g)>=cfg["recover_c"] or initial["kernel"]:
            raise RuntimeError(f"Admission failed: {c}, {g}")
        emit(phase="start",cpu=c,gpu=g)
        procs=[]; rows=[]; rates=[]; limit=initial["cap"]
        result="complete"; previous="normal"; start=time.monotonic()
        voltage=next(p.parent/"microvolts" for p in Path("/sys/class/regulator").glob("*/name") if p.read_text().strip()=="vdd-cpux")
        try:
            start=time.monotonic()
            for _ in range(4):
                procs.append(launch())
            while True:
                t=round(time.monotonic()-start,3)
                state=read()
                c,g,f,k,mode,target=[state[key] for key in ("cpu","gpu","mhz","kernel","mode","cap")]
                rows.append([t,c,g,f,k,mode,target,int(voltage.read_text())])
                if mode in ("invalid","cutoff"):
                    result=mode
                    break
                if t>=duration:
                    break
                if target!=limit:
                    emit(phase="cap",t=t,old=limit,new=target,cpu=c,gpu=g)
                    limit=target
                if mode!=previous:
                    emit(phase="transition",t=t,mode=mode,cpu=c,gpu=g)
                    previous=mode
                for i,p in enumerate(procs):
                    if p.poll() is not None:
                        output=p.communicate()[0]
                        if p.returncode or "Correct operation validated" not in output:
                            raise RuntimeError("CoreMark failed validation: "+output[-400:])
                        rate=float(next(l.split(":")[1] for l in output.splitlines() if "Iterations/Sec" in l))
                        rates.append([t,i,rate])
                        procs[i]=launch()
                if time.monotonic()-start-t>1:
                    result="sampling delay"
                    break
                time.sleep(.10)
        finally:
            for p in procs:
                if p.poll() is None:p.kill()
            for p in procs:p.wait()
        time.sleep(8)
        emit(phase="result",status=result,seconds=rows[-1][0],samples=rows,batches=rates,
             max_sensor_delta=max(abs(x[1]-x[2]) for x in rows),peak=max(x[1] for x in rows),median_mhz=statistics.median(x[3] for x in rows),
             completed_iterations=len(rates)*ITER,cooldown=read(),managed=True)
        return 0 if result in ("complete","cutoff") else 1

def controller(duration,nodes):
    if not 1<=duration<=900 or not nodes or len(set(nodes))!=len(nodes) or not set(nodes)<=set(range(10,255)):
        raise ValueError("Bad duration or workers")
    import fcntl, ipaddress
    prefix = os.environ.get("CPU_WORKER_PREFIX", "10.0.0")
    ipaddress.IPv4Address(prefix+".1")
    lock=(Path.home()/"linpack/run.lock").open("a")
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    binary=(Path.home()/"cpu-bench/bin/coremark").read_bytes()
    if hashlib.sha256(binary).hexdigest()!=DIGEST: raise RuntimeError("Wrong binary")
    source=Path(__file__).read_text()
    output=threading.Lock()
    def one(n):
        cmd=["ssh","-o","BatchMode=yes","-o","StrictHostKeyChecking=yes","-o","UpdateHostKeys=no",
             "-o","ConnectTimeout=8","-o","ServerAliveInterval=30","-o","ServerAliveCountMax=4",
             f"{prefix}.{n}",f"timeout -k 10 {duration+60} python3 - worker {n} {duration}"]
        p=sp.Popen(cmd,stdin=sp.PIPE,stdout=sp.PIPE,text=True)
        p.stdin.write("payload="+repr(base64.b64encode(binary))+"\n"+source)
        p.stdin.close()
        done=False
        for line in p.stdout:
            row=json.loads(line)
            with output:emit(node=n,**row)
            if row["phase"]=="result":done=True
        code=p.wait()
        with output:emit(node=n,phase="exit",code=code)
        return done and code==0
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        return int(not all(list(pool.map(one,nodes))))

if __name__=="__main__":
    if sys.argv[1]=="worker":
        sys.exit(worker(int(sys.argv[2]),int(sys.argv[3]),base64.b64decode(payload)))
    sys.exit(controller(int(sys.argv[1]),list(map(int,sys.argv[2:]))))
