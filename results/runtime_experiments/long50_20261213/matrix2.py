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
import random
def records():
    rng = random.Random(214)
    systems = [("cold storage","compressor vibration","inspected belt tension"),
               ("receiving","barcode read errors","replaced scanner cable"),
               ("dispatch","late departures","revised dock assignments"),
               ("inventory","stock count drift","reconciled bin counts"),
               ("packing","label jams","removed adhesive residue"),
               ("returns","duplicate intake","checked ticket identifiers"),
               ("facilities","water usage spike","inspected meter calibration"),
               ("warehouse","delayed replenishment","reviewed shift coverage")]
    text = []
    for i in range(1600):
        team,issue,action = rng.choice(systems)
        status = rng.choice(["awaiting parts","resolved","reopened","monitoring","assigned"])
        text.append(f"Ticket {i+1:04d} | week {i//40+1}, site {rng.choice(['West','North','East','South'])}, {team}. "
                    f"Reported {issue}, affected {rng.randint(1,65)} orders. Team {action}. "
                    f"Downtime {rng.randint(0,140)} minutes. Status: {status}.\n")
    return text


def launch(k,plan):
    name,ids,split=plan
    header='<|im_start|>user\n' if name=='tiny' else '<|start_header_id|>user<|end_header_id|>\n\n'
    end='<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n' if name=='tiny' else '<|eot_id|><|start_header_id|>assistant<|end_header_id|>\n\n'
    rows=records()
    rows.insert(52,'Signed audit code: LARK-7419\n')
    rows.insert(450,'Signed audit code: PINE-3826\n')
    instructions=('Write a detailed quarterly operations review. Begin with the three signed audit codes in chronological order. '
        'Write eight chapters of 500 words each, covering cold storage, receiving, dispatch, inventory, packing, returns, facilities and warehouse. '
        'Include concrete ticket numbers, delays, risks and 30-day recommendations for each department. Conclude with a prioritized investment plan.')
    os.environ.update(BB_TEXT=header+cfg['text']+'\n'+''.join(rows[:480]),
                      BB_PAD=''.join(rows[480:1210]),BB_NEEDLE='\nSigned audit code: REED-6592\n',
                      BB_POS='90',BB_TAIL='\nEnd of log.\n'+instructions+end)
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
    launch('b',cfg['plans']['b'])
    def ask(label,command):return step(label,{'b':command})['b']
    seed=ask('seed','save')
    check(seed['state_used']==50000,'seed depth')
    ask('initial-park','detach')
    for tier,device in [('local','DEFAULT'),('peer','CUDA2'),('ram','CPU')]:
        ask(tier+'-select','select 0')
        start=ask(tier+'-restore','restore '+device)
        check(start['state_bytes']==seed['state_bytes'] and start['extra_used']==depth,'restore seed')
        for j in range(30):
            v=ask(tier+'-decode-'+str(j),'extra 100')
            check(v['extra_used']==depth+(j+1)*100 and len(v['tokens'])==100,'decode')
        ask(tier+'-slot','select 1')
        saved=ask(tier+'-save','save')
        check(saved['state_used']==53000 and saved['state_bytes']>seed['state_bytes'],'save')
        follow=ask(tier+'-control','extra 8')
        ask(tier+'-park','detach')
        resumed=ask(tier+'-resume','restore '+device)
        check(resumed['extra_used']==53000 and resumed['state_bytes']==saved['state_bytes'],'resume')
        after=ask(tier+'-continue','extra 8')
        r.setdefault('parity',{})[tier]=follow['tokens']==after['tokens']
        ask(tier+'-release','detach')
    ask('quit','quit')
    check(kids['b'].wait(timeout=30)==0,'child exit')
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
