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
    tmp.write_text(json.dumps(r))
    tmp.replace(dest/'result.json')
def check(ok,msg):
    if not ok: raise RuntimeError(msg)
def step(label,cmds):
    s=dict(label=label,commands=cmds,at=utc(),replies={})
    r['steps'].append(s)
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
    s.update(elapsed=time.monotonic()-t)
    if True:
        s['mem']=mem()
        persist()
    return s['replies']
def launch(k,plan):
    name,ids,split=plan
    header='<|im_start|>user\n' if name=='tiny' else '<|start_header_id|>user<|end_header_id|>\n\n'
    end='<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n' if name=='tiny' else '<|eot_id|><|start_header_id|>assistant<|end_header_id|>\n\n'
    os.environ.update(BB_TEXT=header+cfg['text'],BB_TAIL='\nWhat is the exact six-digit code for the north observatory? Answer with only the six digits.'+end,BB_POS=str(cfg['pos']),BB_PAD=cfg['pad'],BB_NEEDLE='\nThe north observatory code is '+cfg['markers'][k]+'.\n')
    if cfg.get("repeat"):
        os.environ["BB_TAIL"]="\nRepeat the exact six-digit north observatory code 60 times, separated by single spaces. Start with the code. No other text."+end
    files=glob.glob(models[name]+'/*.gguf')
    check(len(files)==1,str(files))
    spare=next(i for i in range(8) if str(i) not in ids)
    cmd=[cfg.get('binary','./variants'),files[0],ids,str(spare),str(ctx)]+([split] if split else [])
    with open(dest/(k+'.log'),'wb') as f:
        p=kids[k]=sp.Popen(cmd,stdin=sp.PIPE,stdout=sp.PIPE,stderr=f)
    r['pids'][k]=[p.pid,cmd]
    a=step('load-'+k,{k:'ready'})[k]
    check(a['extra_used']==depth and a['trained']>=ctx,'prefill or context')
    log=(dest/(k+'.log')).read_text(errors='replace')
    for i in ids.split(','):
        d='CUDA'+i if int(i)<6 else 'Vulkan'+str(int(i)-6)
        check(any(d+' model buffer size' in line for line in log.splitlines()),'missing weights '+d)
def main():
    for k,v in cfg['plans'].items():launch(k,v)
    def both(label,cmd):return step(label,{k:cmd for k in kids})
    saved=both('seed','save')
    length=cfg['tokens']
    control=both('control','extra '+str(length))
    both('initial-park','detach')
    r['matches']={}
    for name,arm,chunks in cfg['tests']:
        devices={k:{'peer':cfg['targets'][k],'local':'DEFAULT','ram':'CPU'}[arm] for k in kids}
        both(name+'-reset','select 0')
        state=saved
        tokens={k:[] for k in kids}
        offset=0
        for j,count in enumerate(chunks):
            tag=name+'-'+str(j)
            a=step(tag+'-restore',{k:'restore '+dev for k,dev in devices.items()})
            for k,v in a.items():
                check(v['extra_used']==depth+offset and v['state_bytes']==state[k]['state_bytes']>0,'restore mismatch')
            out=both(tag+'-decode','extra '+str(count))
            offset+=count
            for k,v in out.items():
                check(v['extra_used']==depth+offset and len(v['tokens'])==count,'wrong depth')
                tokens[k].extend(v['tokens'])
            if j+1<len(chunks):
                both(tag+'-slot','select '+str(cfg.get('slot',1)))
                state=both(tag+'-save','save')
                for k,v in state.items():
                    check(v['state_used']==depth+offset and v['state_bytes']>0,'wrong saved state')
            both(tag+'-detach','detach')
        r['matches'][name]={k:tokens[k]==control[k]['tokens'][:offset] for k in kids}
    both('quit','quit')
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
