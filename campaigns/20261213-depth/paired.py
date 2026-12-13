from night2 import *
from completion import exit_code
http_enabled=Path("HTTP_READY").exists()
import shutil
configs={}
for pos in (10,90):
    for n in (4096,8192,16384,32768):
        configs[f'd{n}p{pos}']=dict(binary='/trial/hostkv',text='Read the following field notes and remember the observatory code.\n',pad='The garden was quiet at dawn. A heron flew over the stream. The archivist recorded light rain and a cool breeze. The western trail reopened after lunch.\n',markers=dict(a=str(421037+n+pos),b=str(863104+n+pos)),pos=pos,plans=dict(a=['tiny','0',''],b=['ll','0','']),depth=n,ctx=n+256,flash='on',tokens=32)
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
    if not Path('STOP').exists() and http_enabled and all(x=='pass' for x in results.values()):
        import httpstage
        results.update(httpstage.run_http())
        write('progress.json',dict(start=began,updated=now(),results=results))
except Exception as e:
    err=repr(e)
    traceback.print_exc()
finally:
    try:restored=restore()
    except Exception as e:err=str(err)+' restore '+repr(e)
    code=exit_code(configs,results,http_enabled,restored,err)
    write('terminal.json',dict(start=began,finish=now(),results=results,exit=code,restoration=restored,error=err))
    event('complete',exit=code,restoration=restored)
    print('\a',flush=True)
sys.exit(code)

