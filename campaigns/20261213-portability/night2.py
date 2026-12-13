#!/usr/bin/env python3
import datetime, time, sys, shlex, json, subprocess as sp, os, signal, traceback
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
root='/mnt/shared/experiments/big-bertha/campaigns/20261213-portability/runner'
claim='bb-port-13'
start=time.monotonic()
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def write(name,data):
    p=Path(name+'.tmp')
    p.write_text(json.dumps(data,indent=1))
    p.replace(name)
def event(kind,**kw):
    data=dict(time=now(),kind=kind,**kw)
    print(json.dumps(data),flush=True)
    write('last.json',data)
def ctl(*args,timeout=45):
    return sp.check_output(['python3',os.path.expanduser('~/llm-gateway/tools/rigctl.py'),*args],timeout=timeout,text=True)
def ssh(cmd,timeout=35):
    return sp.check_output(['ssh','-o','BatchMode=yes','-o','ConnectTimeout=10','-o','ServerAliveInterval=15','gpu','cd '+root+' && '+cmd],timeout=timeout,text=True)
def owner():
    return any(c['name']==claim and c['owner']==claim and sorted(c['gpu_ids'])==[0,1,2,3,4,5,3816,5864] for c in json.loads(ctl('claims'))['claims'])
def check():
    if not owner():raise RuntimeError('claim lost')
    status=json.loads(ctl('status','--json'))
    if not status['guard']['loads_admitted'] or not status['guard']['fresh'] or not status['controller']['in_control']:
        raise RuntimeError('controller unavailable or guard hold')
def report(name):
    raw=sp.check_output(['python3','-B','summarize.py',name],cwd='runner',text=True)
    data=json.loads(raw)
    write('receipts/'+name+'.json',data)
    import compare
    compare.generate()
    return data
def run(name,cfg):
    check()
    ctl('renew-claim',claim,'--owner',claim,'--ttl','3600')
    event('start',case=name,cfg=cfg)
    command=shlex.join(['bash','case2.sh',name,json.dumps(cfg,separators=(',',':'))])
    child=sp.Popen(['ssh','-o','BatchMode=yes','-o','ServerAliveInterval=15','gpu','cd '+root+' && '+command])
    stop=False
    while child.poll() is None:
        try:child.wait(timeout=60)
        except sp.TimeoutExpired:
            event('running',case=name)
            try:check()
            except Exception:
                stop=True
                ssh('docker stop -t 10 bbpaired-'+name)
                break
    rc=child.wait(timeout=60)
    data=report(name)
    event('end',case=name,rc=rc,status=data['status'],error=data.get('error',''))
    if stop or data['stop'] or rc not in (0,1) or data.get('cleanup_error') or data.get('exit')!=rc:raise RuntimeError('stop condition '+name)
    return data
def restore():
    if not owner():raise RuntimeError('claim lost before restore')
    if ssh('docker ps --filter name=bbpaired- -q').strip():raise RuntimeError('container still running')
    ctl('unclaim',claim)
    event('released')
    if Path('NO_RESTORE').exists() or ssh('find ../raw -maxdepth 2 -name STOP -print -quit').strip():return 'held'
    checkguard=json.loads(ctl('status','--json'))['guard']
    if not checkguard['loads_admitted'] or not checkguard['fresh']:return 'held'
    for model,gpus in [('qwen3.8:27b','0'),('qwen4:35b-a3b','1,2,3,4,5')]:
        line=ctl('load-model',model,'--use','benchmark','--profile','default','--gpus',gpus,'--ctx','65536','--batch-size','128','--owner','post-reboot-mixed-accelerator-test','--wait','360',timeout=420)
        event('restore',model=model,result=line.splitlines()[0])
    return 'restored'
def queue():
    jobs=[]
    q=('q27','0','')
    q5=('q4','1,2,3,4,5','7,11,8,8,7')
    q4=('q4','2,3,4,5','11,8,8,8')
    vm=('q4','2,3,6,7','10,7,10,10')
    small=('tiny','1','')
    ll=('ll','2','')
    cod=('coder','2,6,7','1,1,1')
    def add(name,a,b=None,x='CUDA3',y=None,depth=64,ctx=4096,tokens=16,reps=1,restore=None,flash='on',requires=None,serial=False):
        plans={'a':a}
        if b:plans['b']=b
        cases=[]
        if y and b:cases.append(('separate',dict(a=x,b=y)))
        cases.append(('shared' if b else 'solo',{k:x for k in plans}))
        cfg=dict(plans=plans,cases=cases,ctx=ctx,depth=depth,tokens=tokens,reps=reps,flash=flash,serial=serial)
        if restore:cfg.update(restore=restore)
        jobs.append((name,cfg,requires))
    add('cuda4',q,q4,'CUDA1','Vulkan0')
    add('park',small,ll,restore='CUDA4')
    add('ram',small,ll,'CPU')
    add('hostram',small,ll,'CPU')
    add('mixed14',q,cod,'CUDA3','CUDA4')
    add('park-vk',small,ll,'CUDA3',restore='Vulkan0',requires='park')
    add('split-vk',q,vm,'CUDA1','CUDA5')
    add('dual-vega',small,ll,'Vulkan0','Vulkan1',reps=3)
    add('park-hybrid',q,q4,'CUDA1',restore='CUDA1',requires='cuda4')
    add('ram-park',small,ll,'CPU',restore='CUDA3',requires='hostram')
    add('heavy',('bolt','0,2,1,3,4','22,7,5,5,5'),None,'CUDA5')
    add('q27-ram',q,x='CPU',requires='hostram')
    add('q4-main',('q4','0,2','3,1'),x='CUDA3')
    add('cuda5-serial',q,q5,'Vulkan0','Vulkan1',serial=True)
    add('coder-control',q,('coder','2,1,5','4,3,3'),'CUDA3','CUDA4')
    add('q27-faoff',q,x='CUDA3',flash='off')
    add('q27-faon',q,x='CUDA3')
    add('q4-faoff',q4,x='CUDA1',flash='off')
    add('q4-faon',q4,x='CUDA1')
    add('mix-old',('q36','0',''),cod,'CUDA3','CUDA4')
    add('moe',('moe','0,2','3,1'),('c7','1',''),'CUDA3','CUDA4')
    add('hybrid-pair',q,('q4','2,3,4,6,7','10,7,7,10,10'),'CUDA1','CUDA5')
    add('balanced',q,('q4','2,1,3,4,5','10,8,8,8,8'),'Vulkan0','Vulkan1')
    add('q4-fast',('q4','0,2','3,1'),('c7','1',''),'CUDA3','CUDA4')
    for d in (256,1024,2048,4096,8192):
        for base in ['cuda4','mixed14','split-vk','cuda5-serial','hybrid-pair','q4-fast','q27-faon','q27-faoff','park','park-vk','hostram','dual-vega','heavy','park-hybrid','q4-faon','q4-faoff','q27-ram','coder-control','balanced','moe']:
            n,c,_=next(row for row in jobs if row[0]==base)
            if d>=4096 and base not in ('cuda4','mixed14','q27-faon','q4-fast','park','dual-vega','q27-ram'):continue
            if d>=8192 and base not in ('q27-faon','park','q27-ram'):continue
            depth=d
            ctx=max(4096,2*d)
            jobs.append((base+'-d'+str(d),dict(c,depth=depth,ctx=ctx,tokens=32,reps=1),base if d==256 else base+'-d'+str({1024:256,2048:1024,4096:2048,8192:4096}[d])))
        if d==256:
            for base in ['cuda4','dual-vega','park','mixed14','hostram','park-hybrid']:
                c=next(row[1] for row in jobs if row[0]==base)
                jobs.append((base+'-repeat',dict(c,depth=128,reps=6),base))
    for d in (16384,32768):
        add('ram-d'+str(d),small,x='CPU',depth=d,ctx=d+1024,tokens=32,requires='hostram-d2048' if d==16384 else 'ram-d16384')
    for name,cfg,requires in jobs:
        if name!='ram' and any('CPU' in m.values() for _,m in cfg['cases']):cfg['binary']='./hostkv'
    return jobs
if __name__=='__main__':
    Path('receipts').mkdir(exist_ok=True)
    if Path('terminal.json').exists():sys.exit('completed directory')
    todo=queue()
    write('queue.json',todo)
    results={}
    began=now()
    error=None
    restored='unknown'
    try:
        if Path('receipts/large01.json').exists()==False:
            report('large01')
        count=0
        for name,cfg,requires in todo:
            if Path('STOP').exists() or time.monotonic()-start>=7*3600-360:break
            prior=Path('receipts/'+name+'.json')
            if prior.exists():
                results[name]=json.loads(prior.read_text())['status']
                continue
            if requires and results.get(requires)!='pass':
                results[name]='skipped'
                event('skip',case=name,needs=requires)
                continue
            data=run(name,cfg)
            results[name]=data['status']
            count=count+1 if data['status']!='pass' else 0
            write('progress.json',dict(start=began,last=now(),results=results,total=len(todo)))
            if count>=5:raise RuntimeError('five consecutive failures')
    except BaseException as exc:
        error=repr(exc)
        traceback.print_exc()
    finally:
        try:restored=restore()
        except BaseException as exc:
            error=str(error)+' restore '+repr(exc)
            traceback.print_exc()
        code=1 if error or restored!='restored' else 2 if 'fail' in results.values() else 0
        receipt=dict(start=began,finished=now(),exit=code,error=error,restoration=restored,
            planned=len(todo),results=results,elapsed_s=time.monotonic()-start)
        write('terminal.json',receipt)
        event('complete',exit=code,restoration=restored)
        print('\a',flush=True)
    sys.exit(code)

