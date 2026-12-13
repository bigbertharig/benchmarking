from night2 import *
import shutil
def config(depth,modes,reps):
    bindings={'host':{'a':'CPU','b':'CPU'},'spare':{'a':'CUDA1','b':'CUDA1'},'mixed':{'a':'CPU','b':'CUDA1'}}
    return dict(binary='./hostkv',plans=dict(a=['q27','0',''],b=['q4','2,3,4,5','11,8,8,8']),depth=depth,tokens=16 if depth==64 else 32,ctx=4096,flash='on',reps=reps,cases=[[x,bindings[x]] for x in modes])
configs={}
for depth in (64,256,2048):
    for tag,text in [('prose','The last ferry left before sunrise. When Mara opened the envelope on the empty pier, she found'),('code','def squares_of_even_numbers(values):\n    """Return the squares of all even integers in order."""\n    return [')]:
        if depth==64 and tag=='code' or depth==2048 and tag=='prose':continue
        cfg=config(depth,['host'],3)
        cfg.update(binary='/trial/hostkv',text=text,restore='DEFAULT',tokens=16)
        cfg['cases'].append(['gpu',dict(a='DEFAULT',b='DEFAULT')])
        configs[tag+str(depth)]=cfg
results={}
err=None
restored='pending'
began=now()
if not os.path.ismount('/media/bryan/shared') or Path('terminal.json').exists():sys.exit(3)
write('queue.json',configs)
check()
try:
    for name,cfg in configs.items():
        if Path('STOP').exists():break
        result=run(name,cfg)
        results[name]=result['status']
        write('progress.json',dict(start=began,updated=now(),results=results))
        if result['status']!='pass':break
except Exception as e:
    err=repr(e)
    traceback.print_exc()
finally:
    try:restored=restore()
    except Exception as e:err=str(err)+' restore '+repr(e)
    code=1 if err or restored!='restored' else 2 if len(results)!=len(configs) or 'fail' in results.values() else 0
    write('terminal.json',dict(start=began,finish=now(),results=results,exit=code,restoration=restored,error=err))
    event('complete',exit=code,restoration=restored)
    print('\a',flush=True)
sys.exit(code)

