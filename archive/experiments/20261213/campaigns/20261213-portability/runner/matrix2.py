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
    if label in ('load-a','load-b','grant','close','return','quit'):
        s['mem']=mem()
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
    import race,random
    from pathlib import Path
    r.update(races=[],checks=[],mismatches=[])
    ref={}
    def both(label,cmd):return step(label,{k:cmd for k in kids})
    def selectslot(i):both('select','select '+str(i))
    def checktokens(k,v,i,label):
        if v!=ref[i][k]:
            r['mismatches'].append([label,k,i])
            if label!='cpu':raise RuntimeError('mismatch '+str(r['mismatches']))
    def bank(i):
        before=mem()
        selectslot(i)
        both('create','attach DEFAULT')
        both('seed','extra 4')
        saved=both('save','save')
        check(all(x['state_bytes']>0 for x in saved.values()),'snapshot empty')
        ref[i]={k:x['tokens'] for k,x in both('control','extra 16').items()}
        used=mem()
        for k,ds in ids.items():
            if i>=2:continue
            for d in ds:
                # Both Vegas are assigned to the same model. Bound each by the larger delta.
                delta=max(used[z]-before[z] for z in ([6,7] if d>=6 else [d]))
                r['cost'][k][str(d)]=max(128,delta+64,r['cost'][k][str(d)])
        both('park','detach')
        r['checks'].append(dict(slot=i,mem=mem(),available=int(Path('/proc/meminfo').read_text().split('MemAvailable:')[1].split()[0])//1024))
        persist()
    ids={k:list(map(int,v[1].split(','))) for k,v in cfg['plans'].items()}
    check(set(ids['a']).isdisjoint(ids['b']),'overlapping devices')
    r['cost']={k:{str(d):0 for d in ds} for k,ds in ids.items()}
    for i in range(2):bank(i)
    os.environ['BB_COST']=json.dumps(r['cost'])
    for j in range(cfg['rounds']):
        procs={}
        for k in kids:
            for i in (0,1):
                name=str(j)+'-'+str(i)
                procs[k,i]=sp.Popen([sys.executable,'/trial/race.py',k,name],stdin=sp.PIPE,stdout=sp.PIPE,text=True)
        for p in procs.values():check(p.stdout.readline().strip()=='ready','client startup')
        for p in procs.values():p.stdin.write('go\n');p.stdin.flush()
        won={}
        for (k,i),p in procs.items():
            value=p.communicate(timeout=25)[0].strip()
            check(p.returncode==0 and value in ('True','False'),'client error')
            if value=='True':
                check(k not in won,'double grant')
                won[k]=i
        check(set(won)==set(kids),'no winner')
        for turn in (0,1):
            slots={k:i^turn for k,i in won.items()}
            names={k:str(j)+'-'+str(i) for k,i in slots.items()}
            if turn:
                for k in kids:check(race.reserve(k,names[k]),'retry')
            step('client',{k:'select '+str(i) for k,i in slots.items()})
            both('grant','restore DEFAULT')
            for k in kids:race.mark(k,names[k],'attached')
            for k,x in both('reply','extra 16').items():checktokens(k,x['tokens'],slots[k],'race')
            for k,x in both('close','detach').items():
                check(not x['extra_used'] and not x['device'],'detach')
                race.mark(k,names[k],'released')
        r['races'].append(dict(round=j,winners=won,retried=True))
        persist()
    both('release','release')
    for rep in range(cfg['reps']):
        modes=['queue','cpu','p1','p2','p4']
        for mode in modes[rep:]+modes[:rep]:
            selectslot(0)
            both('incumbent','restore DEFAULT')
            both('promote','promote')
            selectslot(1)
            if mode=='queue':
                fg=both('queue-run','main 16')
                both('queue-free','release')
                both('queue-restore','restore DEFAULT')
                bg=both('queue-finish','extra 16')
                for k in kids:
                    checktokens(k,fg[k]['tokens'],0,mode)
                    checktokens(k,bg[k]['tokens'],1,mode)
                both('queue-end','detach')
            else:
                both(mode+'-restore','restore '+('CPU' if mode=='cpu' else 'DEFAULT'))
                out=both(mode+'-run','schedule '+('1' if mode=='cpu' else mode[1]))
                for k,x in out.items():
                    checktokens(k,x['foreground'],0,'active')
                    checktokens(k,x['tokens'],1,mode)
                both(mode+'-end','detach')
                both('release','release')
            persist()
    for i in range(2,cfg['slots']):
        check(int(Path('/proc/meminfo').read_text().split('MemAvailable:')[1].split()[0])>9*1024*1024,'RAM floor')
        bank(i)
    for j in range(2):
        order=list(range(cfg['slots']))
        random.Random(501+j).shuffle(order)
        for i in order:
            selectslot(i)
            both('switch','restore DEFAULT')
            for k,x in both('resume','extra 16').items():checktokens(k,x['tokens'],i,'switch')
            both('return','detach')
            persist()
    both('quit','quit')
    check(not r['mismatches'],'CPU parity failed')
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

