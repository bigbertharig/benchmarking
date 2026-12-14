"""Shared roster and guarded, reusable per-worker weight cache."""
import concurrent.futures as cf
import os, json, subprocess, sys, shlex
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from probe import NODES, ROOT, idle, reserve_workers

hosts = [f'worker-{i}' for i in (17,11,12,13,14,16,10)]
fit = Path(os.environ.get('CPU_FIT_DIR', Path.home()/'benchmarking/results/local/fleet/20261213-seven-fit'))
layout = json.loads((fit/'q14-layout.json').read_text())
crcs = json.loads((fit/'q14-crcs.json').read_text())
custom = os.environ.get("CHAT14_PLAN")
if custom:
    data=json.loads(Path(custom).read_text())
    hosts,layout,crcs=data["hosts"],data["layout"],data["crcs"]
    if (not hosts or len(set(hosts))!=len(hosts) or not set(hosts)<=set(NODES)
            or len(hosts)!=len(layout["parts"]) or len(hosts)!=len(crcs)):
        raise ValueError("invalid roster")
count=len(hosts)
ssh = ['ssh','-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=7','-o','ServerAliveInterval=10']

guard = """
import os,sys,time,json,zlib,shutil
from pathlib import Path
cfg=json.loads(sys.argv[1])
if os.uname().nodename!=cfg['host']: raise RuntimeError('wrong worker')
cache=Path.home()/'.cache'/'bertha-chat14'
cache.mkdir(mode=0o700,parents=True,exist_ok=True)
weights=cache/('%08x.bin'%cfg['crc'])
zones={(p/'type').read_text().strip():p/'temp' for p in Path('/sys/class/thermal').glob('thermal_zone*')}
peak=0
def sample():
    global peak
    t=[int(zones[x].read_text())/1000 for x in ('cpu-thermal','gpu-thermal')]
    peak=max(*t,peak)
    if min(t)<10 or max(t)>=75 or abs(t[0]-t[1])>20: raise RuntimeError(t)
    return max(t)
def cool(limit):
    deadline=time.monotonic()+100
    while sample()>limit:
        if time.monotonic()>deadline: raise RuntimeError('cooldown')
        time.sleep(.5)
cool(60)
"""
copy = """
start=time.monotonic()
if weights.exists() and weights.stat().st_size==cfg['weights']:
    print(cfg['host'],'cached',flush=True)
    sys.exit()
if shutil.disk_usage(cache).free<cfg['weights']+1024**3: raise RuntimeError('storage')
tmp=weights.with_suffix('.partial')
crc=0
with open(cfg['file'],'rb',buffering=0) as src,open(tmp,'wb') as dst:
    for a,b in cfg['ranges']:
        src.seek(a)
        while a<b:
            if sample()>61:cool(57)
            data=src.read(min(1048576,b-a))
            if not data:raise EOFError()
            dst.write(data)
            crc=zlib.crc32(data,crc)
            a+=len(data)
            time.sleep(.125)
    dst.flush()
    os.fsync(dst.fileno())
if crc!=cfg['crc'] or tmp.stat().st_size!=cfg['weights']:raise ValueError('corrupt')
tmp.replace(weights)
print(cfg['host'],weights.name,peak,round(time.monotonic()-start,2),flush=True)
"""

def config(i):
    return dict(layout['parts'][i],host=hosts[i],file=layout['parts'][i].get('source',layout['file']),crc=crcs[i])

def command(i,source,cfg):
    return ssh+[NODES[hosts[i]],shlex.join(['timeout','1800','python3','-I','-B','-u','-c',source,json.dumps(cfg)])]

def stage(i):
    idle(NODES[hosts[i]])
    subprocess.run(command(i,guard+copy,config(i)),check=True,stdin=subprocess.DEVNULL)

if __name__=='__main__':
    with reserve_workers(ROOT,{h:NODES[h] for h in hosts}),cf.ThreadPoolExecutor(count) as pool:
        list(pool.map(stage,range(count)))
