import os,sys,time,select,json,subprocess as sp,datetime,traceback,glob
from pathlib import Path
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def mem():
    rows=sp.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],timeout=12,text=True)
    return list(map(int,rows.split()))+[round(int(Path(f'/sys/class/drm/card{i}/device/mem_info_vram_used').read_text())/1048576) for i in (6,7)]
models=dict(q27='/hot/qwen3.8-27b',q4='/hot/qwen4-35b-a3b',bolt='/hot/nemotron-3.5-bolt-74b-a9b',tiny='/tiny',ll='/ll',coder='/coder',c7='/hot/qwen2.5-coder-7b',l70='/hot/llama-3.3-70b',q36='/hot/qwen3.6-27b',moe='/hot/qwen3.6-35b-a3b-strata-xl')
dest=Path(sys.argv[1])
cfg=json.loads(sys.argv[2])
ctx,depth,tok=cfg['ctx'],cfg['depth'],cfg['tokens']
os.environ.update(BB_TEXT=cfg["text"],BB_PREFILL_TOKENS=str(depth),BB_FLASH_ATTN=cfg.get('flash','on'))
r=dict(start=utc(),cfg=cfg,steps=[],status='running',pids={},cold=mem())
kids={}
def persist():
    tmp=dest/'tmp'
    tmp.write_text(json.dumps(r,indent=1))
    tmp.replace(dest/'result.json')
def check(ok,msg):
    if not ok: raise RuntimeError(msg)
def step(label,cmds):
    s=dict(label=label,commands=cmds,at=utc(),replies={})
    r['steps'].append(s)
    persist()
    t=time.monotonic()
    for k,c in cmds.items():
        if c!='ready':
            kids[k].stdin.write((c+'\n').encode())
            kids[k].stdin.flush()
    for k,c in cmds.items():
        p=kids[k]
        check(select.select([p.stdout],[],[],max(0,900+t-time.monotonic()))[0],'timeout '+k+c)
        raw=p.stdout.readline()
        check(raw,'EOF '+k+c)
        a=s['replies'][k]=json.loads(raw)
        check(a['ok'] and a['event']==c.split()[0],'bad reply '+k+c)
        if c.startswith(('attach','restore')):
            check(a['device']==c.split()[1],'wrong device')
    s.update(elapsed=time.monotonic()-t,mem=mem())
    persist()
    return s['replies']
def launch(k,plan):
    name,ids,split=plan
    files=glob.glob(models[name]+'/*.gguf')
    check(len(files)==1,str(files))
    spare=next(i for i in range(8) if str(i) not in ids)
    cmd=[cfg.get('binary','./variants'),files[0],ids,str(spare),str(ctx)]+([split] if split else [])
    with open(dest/(k+'.log'),'wb') as f:
        p=kids[k]=sp.Popen(cmd,stdin=sp.PIPE,stdout=sp.PIPE,stderr=f)
    r['pids'][k]=[p.pid,cmd]
    a=step('load-'+k,{k:'ready'})[k]
    check(a['main_used']==depth,'prefill')
    log=(dest/(k+'.log')).read_text(errors='replace')
    for i in ids.split(','):
        d='CUDA'+i if int(i)<6 else 'Vulkan'+str(int(i)-6)
        check(any(d+' model buffer size' in line for line in log.splitlines()),'missing weights '+d)
def main():
    for k,v in cfg['plans'].items():launch(k,v)
    def both(label,command):return step(label,{k:command for k in kids})
    both('control-attach','attach DEFAULT')
    n=tok*(1+2*cfg['reps']*len(cfg['cases']))
    control=both('control','extra '+str(n))
    both('control-detach','detach')
    both('seed','attach DEFAULT')
    seed=both('first','extra '+str(tok))
    saved=both('park','save')
    for k in kids:
        check(seed[k]['tokens']==control[k]['tokens'][:tok] and saved[k]['state_bytes']>0 and not saved[k]['extra_used'],'seed')
    r['warm']=mem()
    offset=0
    def match(out,key):
        nonlocal offset
        for k,v in out.items():
            check(len(v[key])==tok and v[key]==control[k]['tokens'][offset:offset+tok] and v['main_used']==depth+offset+tok,'primary mismatch '+k+' '+str(offset))
        offset+=tok
    match(both('warmup','main '+str(tok)),'tokens')
    prior={}
    for i in range(cfg['reps']):
        for mode,bindings in (cfg['cases'][::-1] if i%2 else cfg['cases']):
            match(both(mode+'-solo','main '+str(tok)),'tokens')
            restored=step(mode+'-restore',{k:'restore '+d for k,d in bindings.items()})
            for k,v in restored.items():
                check(v['state_bytes']==saved[k]['state_bytes'] and v['extra_used']==depth+tok,'bad restore')
                if mode=='host':check('CPU KV buffer size' in (dest/(k+'.log')).read_text(errors='replace'),'missing CPU')
            out=both(mode+'-duet','duet '+str(tok))
            match(out,'foreground')
            for k,v in out.items():
                check(v['tokens']==control[k]['tokens'][tok:2*tok] and v['extra_used']==depth+2*tok,'secondary mismatch '+k)
            v=both(mode+'-detach','detach')
            check(all(not a['extra_used'] and not a['device'] for a in v.values()),'detach')
            now=mem()
            if mode in prior:check(max(x-y for x,y in zip(now,prior[mode]))<=32,'warm growth')
            else:prior[mode]=now
    check(offset==n,'coverage')
    step('quit',{k:'quit' for k in kids})
    for p in kids.values():check(p.wait(timeout=30)==0,'child exit')
try:
    main()
    r['status']='pass'
except Exception as e:
    r.update(status='fail',error=str(e))
    traceback.print_exc()
finally:
    for p in kids.values():
        if p.poll() is None:p.kill()
        p.wait()
    time.sleep(2)
    r.update(after=mem(),finish=utc(),exits={k:p.returncode for k,p in kids.items()})
    if max(abs(x-y) for x,y in zip(r['after'],r['cold']))>32:
        r.update(status='fail',cleanup_error=True)
    persist()
sys.exit(int(r['status']!='pass'))

