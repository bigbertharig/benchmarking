from night2 import *
def cfg(depth):
    split=','.join(map(str,json.loads(Path('plan.json').read_text())['split']))
    return dict(plans={'a':['bolt','0,2,1,3,4',split]},binary='./hostkv',depth=depth,ctx=4096,tokens=16 if depth==64 else 32,reps=1,flash='on',cases=[['spare',{'a':'CUDA5'}]])
configs={f'bolt{d}':cfg(d) for d in (64,256,1024,2048)}
results={}
err=None
restored='pending'
began=now()
if not os.path.ismount('/media/bryan/shared') or Path('terminal.json').exists():sys.exit(3)
write('queue.json',configs)
if not owner():sys.exit('missing claim')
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

