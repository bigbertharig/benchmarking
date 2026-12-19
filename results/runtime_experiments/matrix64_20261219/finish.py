"""Run on the rig from the campaign directory after starting both review lanes."""
from pathlib import Path
import json
import subprocess
import sys
import time

here = Path.cwd()
repo = Path.home() / 'benchmarking'
tools = repo / 'scripts/integration'
sys.path.insert(0,str(repo/'scripts/active'))
from cohort_matrix import COHORT
data = json.loads((repo/'model_library_export.json').read_text())
items = {i['model']:i for i in data['summary']['models']}
out = here/'hardware'
out.mkdir(exist_ok=True)

def run(*args):
    print(time.ctime(),*args,flush=True)
    result = subprocess.run([sys.executable,*args])
    print('exit',result.returncode,flush=True)
    return result.returncode

def wait(pid):
    while Path('/proc',pid).exists():
        time.sleep(15)

def hardware():
    for model in COHORT:
        q = items[model]['qualification']
        tag = model.replace(':','_').replace('.','_')
        if q['best_measured_64k'] is None:
            dest = out/(tag+'_speed.json')
            if not dest.exists():
                run(tools/'throughput_run.py',model,dest,'--gpus','0')
    for size in (65536,131072):
        for model in COHORT:
            if (items[model]['qualification']['slots'][str(size)] or 0)>=2:
                continue
            tag = model.replace(':','_').replace('.','_')+'_'+str(size)
            dest = out/(tag+'.json')
            if dest.exists():
                continue
            profile = 'interactive' if model=='qwen3.8:27b' else 'default'
            run(tools/'native_slot_capacity.py',model,'--profile',profile,'--gpus','0',
                '--case',f'2x{size}','--depth-fraction','0.9','--max-tokens','512',
                '--run-id','matrix19-'+tag,'--output',dest)

if __name__=='__main__':
    primary,secondary=sys.argv[1:]
    wait(secondary)
    result = run(here/'benchmarking-campaign/scripts/active/run_campaign.py',
                 here/'cohort_quality.json','--run-id','matrix-quality-1219',
                 '--max-active-models','1','--on-failure','continue')
    wait(primary)
    hardware()
    print('Public runner exit',result,'Inspect all receipts before publication.')
