from night2 import *
import shutil
configs={}
def add(name,a,b):
    configs[name]=dict(binary='/trial/hostkv',text='The wildlife survey began in the early morning.',plans=dict(a=a,b=b),depth=64,ctx=4096,flash='on',tokens=16,slots=6,rounds=3,reps=3)
add('small',['tiny','1',''],['ll','2',''])
add('swapped',['tiny','2',''],['ll','1',''])
add('cuda14',['q27','0',''],['coder','2,1,5','4,3,3'])
add('mixed14',['q27','0',''],['coder','2,6,7','1,1,1'])
add('hybrid35',['q27','0',''],['q4','2,3,4,6,7','10,7,7,10,10'])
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
        if result['status']!='pass':event('failed-case',case=name)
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

