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
    ref=step('reference',{k:f'main {tok}' for k in kids})
    second=step('continuation',{k:f'main {tok}' for k in kids})
    third=step('third',{k:f'main {tok}' for k in kids})
    warm=mem()
    r['warm']=warm
    prior={}
    for i in range(cfg['reps']):
        for mode,bindings in (cfg['cases'][::-1] if i%2 else cfg['cases']):
            attach={k:'attach '+d for k,d in bindings.items()}
            if cfg.get('serial'):
                for k,c in attach.items():step(mode+'-attach-'+k,{k:c})
            else:step(mode+'-attach',attach)
            for k,d in bindings.items():
                if d=='CPU':
                    log=(dest/(k+'.log')).read_text(errors='replace')
                    check('CPU KV buffer size' in log,'CPU cache not confirmed')
            a=step(mode+'-decode',{k:f'extra {tok}' for k in bindings})
            for k,v in a.items():
                check(v['tokens']==ref[k]['tokens'] and v['extra_used']==depth+tok,'reference mismatch '+k+' '+mode)
            saved=step(mode+'-save',{k:'save' for k in bindings})
            check(all(b['state_bytes']>0 and b['extra_used']==0 for b in saved.values()),'save')
            restored=step(mode+'-restore',{k:'restore DEFAULT' for k in bindings})
            for k,c in restored.items():
                check(c['state_bytes']==saved[k]['state_bytes'] and c['extra_used']==depth+tok,'restore')
            for index,expected in enumerate([second,third]):
                out=step(mode+'-resume'+str(index),{k:f'extra {tok}' for k in bindings})
                for k,v in out.items():
                    check(v['tokens']==expected[k]['tokens'] and v['extra_used']==depth+(index+2)*tok,'resumed mismatch '+k)
            v=step(mode+'-detach',{k:'detach' for k in bindings})
            check(all(not a['extra_used'] and not a['device'] for a in v.values()),'detach')
            a=step(mode+'-survive',{k:f'main {tok}' for k in kids})
            check(all(len(x['tokens'])==tok for x in a.values()),'survival')
            if i>=1:
                now=mem()
                if mode in prior:
                    check(max(x-y for x,y in zip(now,prior[mode]))<=32,'warm growth')
                else:prior[mode]=now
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

