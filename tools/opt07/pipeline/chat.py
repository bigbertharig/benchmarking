"""Controller for dense Qwen stages. SSH control and optional intra-group TCP reductions."""
from stage import *
import contextlib, hashlib, struct, time, threading

base=Path(os.environ.get('CPU_BUILD_DIR', Path.home()/'benchmarking/results/local/campaigns/cooperative-cpu'))
results=Path(os.environ.get('CPU_CHAT_DIR', Path.home()/'benchmarking/results/local/fleet/20261213-chat14'))
stop={128247,151643,151645,151662,151663,151664}
clock=time.monotonic

# Monitor both thermal zones independently of graph execution.
worker=guard+"""
import signal,subprocess,tempfile,hashlib
# Keep the limit scoped to the lifetime of the parent pipe, including SSH loss.
limit_script = """ + repr("""set -eu
f=/sys/devices/system/cpu/cpufreq/policy0/scaling_max_freq
old=$(cat "$f")
if [ "$old" -le "$1" ]; then echo ready; cat >/dev/null; exit 0; fi
restore() { if [ "$(cat "$f")" = "$1" ]; then echo "$old" > "$f"; fi; }
trap 'restore "$1"' EXIT
trap 'exit 1' HUP INT TERM
echo "$1" > "$f"
echo ready
cat >/dev/null
""") + """
limiter=subprocess.Popen(['sudo','-n','sh','-c',limit_script,'chat14',str(cfg['mhz']*1000)],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
if limiter.stdout.readline()!=b'ready\\n':raise RuntimeError('clock limit failed')
import atexit
def restore():
    limiter.stdin.close()
    limiter.wait(timeout=6)
atexit.register(restore)
def health():
    mem={s.split(':')[0]:int(s.split()[1]) for s in Path('/proc/meminfo').read_text().splitlines()}
    if mem['MemAvailable']<192*1024: raise RuntimeError('low memory')
    return mem['MemAvailable']//1024,mem['SwapFree']
avail,swap=health()
if avail*1048576 < cfg['weights']+cfg['cap']*(cfg['limit']-cfg['first'])*4096//cfg.get('width',1)+256*1048576: raise RuntimeError('admission memory')
with tempfile.TemporaryDirectory(prefix='chat14-',dir=cache if cfg['temporary'] and not (cfg['shared'] or cfg['ram']) else None) as tmp:
    binary=Path(tmp)/'stage'
    spec=Path(tmp)/'manifest'
    shutil.copyfile(cfg['exe'],binary)
    if hashlib.sha256(binary.read_bytes()).hexdigest()!=cfg['sha']:raise ValueError('exe')
    binary.chmod(0o700)
    spec.write_text(cfg['spec'])
    inherited=()
    if cfg['shared']:
        weights=Path(cfg['source'])
        if weights.stat().st_size!=cfg['weights']:raise ValueError('shared shard size')
    elif cfg['temporary'] or cfg['ram']:
        if cfg['ram']:
            fd=os.memfd_create('qwen-shard')
            weights=Path('/proc/self/fd')/str(fd)
            inherited=(fd,)
        else:
            if shutil.disk_usage(tmp).free<cfg['weights']+512*2**20:
                raise RuntimeError('temporary storage')
            weights=Path(tmp)/'weights'
        with open(cfg['file'],'rb',buffering=0) as src,weights.open('wb' if inherited else 'xb') as dst:
            for a,b in cfg['ranges']:
                src.seek(a)
                drop=a
                while a<b:
                    if sample()>62:cool(58)
                    if health()[1]<swap-16384:raise RuntimeError('swap growth')
                    chunk=src.read(min(b-a,2**20))
                    if not chunk:raise EOFError('weights')
                    dst.write(chunk)
                    a+=len(chunk)
                    if a-drop>=8*2**20 or a==b:
                        os.posix_fadvise(src.fileno(),drop,a-drop,os.POSIX_FADV_DONTNEED)
                        drop=a
                    time.sleep(.095)
        if weights.stat().st_size!=cfg['weights']:raise RuntimeError('weight size')
        print('staged',cfg['weights'],file=sys.stderr)
    crc=0
    with weights.open('rb') as f:
        while data:=f.read(2**20):
            if sample()>62:cool(58)
            if health()[1]<swap-16384:raise RuntimeError('swap growth')
            crc=zlib.crc32(data,crc)
            time.sleep(.125 if cfg["shared"] else .040)
    if crc!=cfg['crc']:raise ValueError('shard checksum')
    cool(60)
    p=subprocess.Popen([str(binary),str(weights),str(spec),str(cfg['cap']),str(cfg['threads']),str(cfg['decode_threads']),*map(str,cfg['geometry']),*cfg.get('mesh',[])],pass_fds=inherited)
    for fd in inherited:os.close(fd)
    paused=False
    pauses=0
    minimum=avail
    last=time.monotonic()
    try:
        while p.poll() is None:
            temp=sample()
            av,s=health()
            minimum=min(av,minimum)
            if swap-s>16384:raise RuntimeError('swap growth')
            if not paused and temp>=64:
                p.send_signal(signal.SIGSTOP)
                paused=True
                pauses+=1
                since=time.monotonic()
            elif paused and temp<59:
                p.send_signal(signal.SIGCONT)
                paused=False
            elif paused and time.monotonic()-since>90:raise RuntimeError('cooldown timeout')
            if time.monotonic()-last>10:
                print('sample',temp,peak,minimum,pauses,file=sys.stderr)
                last=time.monotonic()
            time.sleep(.12)
        if p.returncode:raise RuntimeError(('decoder',p.returncode))
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
        print('closed',peak,minimum,pauses,p.returncode,file=sys.stderr)
"""

def encode(text):
    return list(map(int,subprocess.check_output([base/'tok14',layout['file'],'encode'],input=text.encode()).split()))

def decode(ids):
    return subprocess.check_output([base/'tok14',layout['file'],'decode'],input=' '.join(map(str,ids)).encode()).decode(errors='replace')

def turn(text,follow=False):
    if '<|' in text: raise ValueError('special token')
    return ('<|im_end|>\n' if follow else '')+'<|im_start|>user\n'+text+'<|im_end|>\n<|im_start|>assistant\n'

WIRE_MODES=("fp32","fp16","q8","fp32-pool","fp16-pool","q8-pool","scatter-pool","q4-pool","q4-fused","q8-fused","q4-neon","q8-neon")


def storage_modes(env):
    shared=env.get("TP_SHARED")=="1"
    ram=env.get("TP_RAM")=="1"
    if shared and ram:
        raise ValueError("select only one weight source")
    return shared,ram


def validate_shared(parts):
    for part in parts:
        if not part.get("source") or part.get("ranges")!=[[0,part["weights"]]]:
            raise ValueError("shared mode requires complete prepacked files")


def partition(parts, groups, layers):
    if groups is None:return [[i] for i in range(len(parts))]
    if not groups or sum(w for w,_ in groups)!=len(parts):raise ValueError("roster size")
    result=[]
    i=start=0
    for g,(width,n) in enumerate(groups):
        if width not in (1,2,4,8) or n<=0:raise ValueError("invalid group")
        result.append(list(range(i,i+width)))
        for local in range(width):
            part=parts[i]
            if [part[k] for k in ("group","local","width","first","limit")]!=[g,local,width,start,start+n]:
                raise ValueError("inconsistent group")
            i+=1
        start+=n
    if i!=len(parts) or start!=layers:raise ValueError("incomplete layout")
    return result


def geometry(info, specs, widths=(1,1)):
    if info is None:
        return (5120,40,48,152064)
    dims=(info["embedding_length"],info["attention.head_count"],info["block_count"])
    if (info["arch"]!="qwen3" or dims not in ((1024,16,28),(2048,16,28),(2560,32,36),(4096,32,36))
            or info["attention.head_count_kv"]!=8 or info["attention.key_length"]!=128
            or info["attention.value_length"]!=128 or info["rope.freq_base"]!=1e6
            or abs(info["attention.layer_norm_rms_epsilon"]-1e-6)>1e-10):
        raise ValueError("unsupported attention geometry")
    fields={row.split()[0]:row.split() for spec in specs for row in spec.splitlines()[1:]}
    if len(specs)==widths[0] and "output.weight" not in info["other"]:
        fields["output.weight"]=fields["token_embd.weight"]
    if "output.weight" not in fields or fields["output.weight"][2]!=fields["token_embd.weight"][2] or int(fields["output.weight"][3])*widths[-1]!=int(fields["token_embd.weight"][3])*widths[0]:
        raise ValueError("missing or incompatible output head")
    return (*dims,int(fields["output.weight"][3])*widths[-1])


class Session:
    def __init__(self,folder,cap=4096,threads=2,mhz=816,decode_threads=None):
        if mhz not in (648,816,960,1008):raise ValueError("invalid clock")
        self.wire=os.environ.get("TP_WIRE","fp32")
        if self.wire not in WIRE_MODES:raise ValueError("unknown wire mode")
        self.shared,self.ram=storage_modes(os.environ)
        if self.shared or self.ram:
            validate_shared(layout["parts"])
        self.mhz=mhz
        self.folder=folder
        self.cap=cap
        self.threads=threads
        self.decode_threads=decode_threads or threads
        self.procs=[]
        self.pos=0
        self.specs=data["specs"] if custom else json.loads((results/'specs.json').read_text())
        model=data.get("model") if custom else None
        self.groups=partition(layout["parts"],data.get("groups") if custom else None,model["block_count"] if model else 48)
        self.geometry=geometry(model,self.specs,list(map(len,self.groups)))
        self.exe=(base/'stage-qwen').resolve()
        self.digest=hashlib.sha256(self.exe.read_bytes()).hexdigest()

    def emit(self,event,**kw):
        line=json.dumps(dict(event=event,time=time.time(),**kw),ensure_ascii=False)
        print(line,flush=True)
        with (self.folder/'events.jsonl').open('a') as f: print(line,file=f)

    def open(self):
        import secrets
        port=str(30000+secrets.randbelow(12000))
        self.emit('start',wire=self.wire,shared=self.shared,ram=self.ram,groups=self.groups,hosts=hosts,cap=self.cap,threads=self.threads,mhz=self.mhz,decode_threads=self.decode_threads,sha=self.digest)
        with cf.ThreadPoolExecutor(count) as pool:
            list(pool.map(idle,[NODES[h] for h in hosts]))
            for i,h in enumerate(hosts):
                cfg=dict(config(i),shared=self.shared,ram=self.ram,temporary=bool(custom and data.get('temporary')),geometry=self.geometry,spec=self.specs[i],sha=self.digest,exe=str(self.exe),cap=self.cap,threads=self.threads,mhz=self.mhz,decode_threads=self.decode_threads)
                if cfg.get("width",1)>1:
                    cfg["mesh"]=[str(cfg["local"]),port,*[NODES[hosts[j]] for j in self.groups[cfg["group"]]]]
                with (self.folder/(h+'.log')).open('wb') as err:
                    self.procs.append(subprocess.Popen(command(i,worker,cfg),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err))
            def ready(i):
                if self.procs[i].stdout.read(4)!=struct.pack('<i',12347): raise RuntimeError(hosts[i]+' failed to start or needs a rebuild')
                self.emit('ready',host=hosts[i])
            list(pool.map(ready,range(count)))

    def close(self):
        for p in self.procs:
            with contextlib.suppress(BrokenPipeError):p.stdin.close()
        for p in self.procs:
            try:p.wait(timeout=100)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        codes=[p.returncode for p in self.procs]
        self.emit('closed',codes=codes)
        return codes

    def stage(self,i,pos,n,predict,data):
        t=clock()
        packet=struct.pack('<iii',pos,n,int(predict)+2*WIRE_MODES.index(self.wire))+data
        for j in self.groups[i]:
            p=self.procs[j]
            p.stdin.write(packet)
            p.stdin.flush()
        size=self.geometry[0]*n*4 if i<len(self.groups)-1 else (8 if predict else 4)
        result=None
        for j in self.groups[i]:
            reply=self.procs[j].stdout.read(size)
            if len(reply)!=size:raise RuntimeError(hosts[j]+' short output')
            if result is not None and reply!=result:raise RuntimeError('rank disagreement')
            result=reply
        return result,round(clock()-t,4)

    def forward(self,ids,predict=True):
        n=len(ids)
        if not 1<=n<=32 or self.pos+n>self.cap:raise ValueError('batch or context limit')
        data=struct.pack('<'+'i'*n,*ids)
        times=[]
        for i in range(len(self.groups)):
            data,dt=self.stage(i,self.pos,n,predict,data)
            times.append(dt)
        self.pos+=n
        self.emit('step',pos=self.pos,n=n,stage_s=times)
        if predict:return struct.unpack('<if',data)

    def prefill(self,ids,batch):
        if not ids or batch<1 or batch>32 or self.pos+len(ids)>self.cap:
            raise ValueError('invalid prompt batch')
        if len(ids)<=batch:return self.forward(ids)
        # One serial queue per group. Group k+1 may consume the previous batch
        # while group k processes the next batch at a later cache position.
        def process(i,prev,pos,n,predict):
            data,ts=prev.result()
            data,dt=self.stage(i,pos,n,predict,data)
            return data,ts+[dt]
        pending=[]
        with contextlib.ExitStack() as stack:
            queues=[stack.enter_context(cf.ThreadPoolExecutor(1)) for _ in self.groups]
            for a in range(0,len(ids),batch):
                seq=ids[a:a+batch]
                n=len(seq)
                future=cf.Future()
                future.set_result((struct.pack('<'+'i'*n,*seq),[]))
                for i,q in enumerate(queues):
                    future=q.submit(process,i,future,self.pos+a,n,a+n==len(ids))
                pending.append((n,future))
            for n,future in pending:
                data,times=future.result()
                self.pos+=n
                self.emit('batch',pos=self.pos,n=n,stage_s=times)
        return struct.unpack('<if',data)

    def chat(self,text,limit,follow=False,batch=24):
        if not follow:self.pos=0
        ids=encode(turn(text,follow))
        if self.pos+len(ids)+limit>self.cap:raise ValueError('context exhausted')
        self.emit('prompt',pos=self.pos,ids=ids)
        start=clock()
        output=self.prefill(ids,batch)
        first=clock()
        answer=[]
        reached=False
        for j in range(limit):
            token,score=output
            self.emit('token',id=token,logit=score)
            if token in stop:
                reached=True
                break
            answer.append(token)
            output=self.forward([token],j+1<limit)
        end=clock()
        result=decode(answer)
        self.emit('reply',text=result,ids=answer,stop=reached,ttft=first-start,
                  prefill=len(ids)/(first-start),decode=len(answer)/(end-first) if answer else None,
                  elapsed=end-start,context=self.pos)
        return result

def run(name,func,cap=4096,threads=2,mhz=816,decode_threads=None):
    folder=results/name
    folder.mkdir()
    sess=Session(folder,cap,threads,mhz,decode_threads)
    code=1
    try:
        with reserve_workers(ROOT,{h:NODES[h] for h in hosts}):
            try:
                sess.open()
                func(sess)
            finally:
                codes=sess.close()
            if any(codes):raise RuntimeError('worker failed')
        code=0
    finally:
        (folder/'receipt.json').write_text(json.dumps(dict(exit_code=code,finish=time.time(),pos=sess.pos)))

if __name__=='__main__':
    def smoke(s):
        s.chat("What is 2 + 2? Reply with just the number.",5)
        s.chat("Add 3 to that. Number only.",5,True)
    run(sys.argv[1],smoke)
