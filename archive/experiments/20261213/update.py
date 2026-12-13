from pathlib import Path
import subprocess,time,json,os
base=Path(__file__).resolve().parent
os.chdir(base)
for name in ('20261213-paired','20261213-bolt'):
    path=Path('campaigns')/name
    for i in range(240):
        if (path/'terminal.json').exists():break
        if i%2==0:subprocess.run(['python3','-B','review.py'],check=True)
        time.sleep(60)
    else:raise RuntimeError('No terminal receipt '+name)
    subprocess.run(['python3','-B','review.py'],check=True)
    summary=json.loads((path/'terminal.json').read_text())
    brief=Path('project')/('01-chat-pool.md' if name.endswith('paired') else '05-research.md')
    with brief.open('a') as out:
        print('\n## Pi follow-up '+name+'\n',file=out)
        print('See [verified measurements](../RESULTS.md) and [terminal receipt](../campaigns/'+name+'/terminal.json).',summary.get('results',{}),'Restoration:',summary.get('restoration'),file=out)
    if name.endswith('paired') and summary.get('restoration')!='held':break
print('Completed',flush=True)

