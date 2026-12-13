import night2 as n
import datetime as dt,subprocess as sp,time,json,shlex,re,sys
from pathlib import Path
def active():
    return sp.check_output(['systemctl','--user','show','bb-bolt-13','-p','ActiveState','--value'],text=True).strip()
def run():
    if Path('terminal.json').exists():
        t=json.loads(Path('terminal.json').read_text())
        return dict(status='finished',exit=t['exit'],restoration=t['restoration'],error=t.get('error'))
    if Path('STOP').exists() or Path('NO_RESTORE').exists():return dict(status='operator hold')
    last=json.loads(Path('last.json').read_text())
    name=last.get('case','')
    age=time.time()-dt.datetime.fromisoformat(last['time']).timestamp()
    state=active()
    info=dict(unit=state,case=name,event=last['kind'],heartbeat_age_s=round(age))
    if not re.fullmatch('[a-z0-9-]+',name) or last['kind'] not in ('start','running','end','skip'):
        return dict(info,status='transition')
    n.check()
    if state=='active':
        if last['kind'] in ('skip','end'):return dict(info,status='between cases')
        cmd="python3 -c "+shlex.quote(Path('gpu_check.py').read_text())+" "+name
        output=n.ssh(cmd,timeout=50).splitlines()
        sample=json.loads(output[0])
        info.update(sample)
        if len(output)>1:return dict(info,status='recovered',action=output[1:])
        if age>180 or sample['age']>=600 or sample['sample_age']>30 or sample['warnings']:
            return dict(info,status='attention')
        return dict(info,status='healthy')
    return dict(info,status='attention')
def tick():
    for attempt in range(2):
        try:
            r=run()
            break
        except Exception as e:
            r=dict(status='check failed',error=str(e)[:240])
            if not attempt:time.sleep(15)
    r['time']=n.now()
    n.write('watch-latest.json',r)
    with open('checks.jsonl','a') as f: print(json.dumps(r),file=f)
    print(json.dumps(r),flush=True)
    return r['status']=='finished'
while True:
    start=time.monotonic()
    if tick() or '--once' in sys.argv or time.time()>dt.datetime.fromisoformat('2026-12-13T22:00:00+00:00').timestamp():break
    time.sleep(max(0,600-time.monotonic()+start))

