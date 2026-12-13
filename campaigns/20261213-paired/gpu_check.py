import os,sys,subprocess as sp,time,json
from pathlib import Path
d=Path('../raw')/sys.argv[1]
def snap():
    p=d/'result.json'
    r=json.loads(p.read_text())
    step=r['steps'][-1]
    row=json.loads((d/'power.jsonl').read_text().splitlines()[-1])
    return dict(phase=step['label'],mtime=p.stat().st_mtime_ns,age=round(time.time()-p.stat().st_mtime),warnings=row['warnings'],sample_age=round(time.time()-(d/'power.jsonl').stat().st_mtime),status=r['status'])
a=snap()
print(json.dumps(a),flush=True)
if a['status']!='running' or a['age']<600 or a['warnings'] or a['sample_age']>15 or (d/'STOP').exists():sys.exit()
cid=sp.check_output(['docker','inspect','--format','{{.Id}}','bbpaired-'+d.name],text=True).strip()
# Act only if an expected child is already gone and another is blocking the paired read.
def missing():
    records=json.loads((d/'result.json').read_text())
    expected=records['steps'][-1]['commands']
    if not expected or 'quit' in expected.values():return False
    dead=False
    for k in expected:
        pid=records['pids'][k][0]
        data=sp.check_output(['docker','exec',cid,'python3','-c','from pathlib import Path; p=Path("/proc/'+str(int(pid))+'/stat"); print(p.read_text().split()[2] if p.exists() else "gone")'],text=True).strip()
        dead |= data in ('Z','gone')
    return dead
if missing():
    time.sleep(5)
    b=snap()
    if a['mtime']==b['mtime'] and not b['warnings'] and b['sample_age']<15 and missing() and not (d/'STOP').exists():
        # SIGTERM only to the remaining native child. Parent records EOF and cleans up.
        code="""import json,sys,os,signal
from pathlib import Path
p=Path(sys.argv[1])/'result.json'
r=json.loads(p.read_text())
for pid,argv in r['pids'].values():
    path=Path('/proc')/str(pid)/'cmdline'
    if path.exists() and path.read_bytes().decode().rstrip(chr(0)).split(chr(0))==argv and p.stat().st_mtime_ns==int(sys.argv[2]):
        os.kill(pid,signal.SIGTERM)
        print('closed stranded child',pid)"""
        sp.run(['docker','exec',cid,'python3','-c',code,'/results',str(a['mtime'])],check=True)

