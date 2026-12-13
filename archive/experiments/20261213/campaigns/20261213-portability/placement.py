"""Offline hardware fit check. Outputs stable device IDs, never a runtime command."""
import json, csv, math, argparse
from pathlib import Path

root = Path(__file__).resolve().parent

def load(path):
    return json.loads(path.read_text())

def inventory():
    lines = (root/'devices.txt').read_text().splitlines()
    start = next(i for i,l in enumerate(lines) if l.startswith('index,'))+1
    cards = []
    for index, name, uid, pci, size in csv.reader(lines[start:start+6],skipinitialspace=True):
        assert int(index)==len(cards)
        cards.append(dict(id=uid, backend='CUDA', model=name, free_mib=int(size.split()[0])))
    for i in range(start+6,len(lines),2):
        cards.append(dict(id='pci:'+lines[i].split('/')[-1],backend='Vulkan',
                          model='RX Vega VEGA10',free_mib=int(lines[i+1])//1048576))
    return cards

def requirements(case):
    if not case.isalnum():raise ValueError('Invalid case')
    report=load(root/'receipts'/(case+'.json'))
    if report['status']!='pass' or report['stop'] or report['exit']!=0:
        raise ValueError('Case did not pass')
    devices=report['power']['devices']
    cards=inventory()
    for key,(model,ids,split) in report['cfg']['plans'].items():
        for pos,idx in enumerate(map(int,ids.split(','))):
            c=cards[idx]
            # Neither DRM order nor a Vulkan index alone proves physical identity.
            peaks=[devices[c['id']]] if c['backend']=='CUDA' else [devices['card6'],devices['card7']]
            peak=math.ceil(max(p['peak_used_mib'] for p in peaks))
            yield dict(role=key+str(pos),model=model,backend=c['backend'],device=c['model'],
                       split=split,observed_mib=peak)

def fit(needs,cards,margin):
    if type(margin)!=int or margin<0:raise ValueError('Invalid margin')
    ids=[c['id'] for c in cards]
    if any(type(i)!=str or not i.strip() for i in ids) or len(ids)!=len(set(ids)):
        raise ValueError('Missing or duplicate hardware ID')
    if any(type(c['free_mib'])!=int or c['free_mib']<0 for c in cards):
        raise ValueError('Missing or invalid memory reading')
    assignment={}
    for n in sorted(needs,key=lambda n:-n['observed_mib']):
        choices=[c for c in cards if c['id'] not in assignment.values()
                 and c['backend']==n['backend'] and c['model']==n['device']
                 and c['free_mib']>=n['observed_mib']+margin]
        if not choices:raise ValueError('No qualified free card for '+n['role'])
        assignment[n['role']]=min(choices,key=lambda c:(c['free_mib'],c['id']))['id']
    return assignment

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('case')
    p.add_argument('inventory',type=Path)
    p.add_argument('--margin',type=int,required=True,help='Extra MiB per device')
    args=p.parse_args()
    needs=list(requirements(args.case))
    print(json.dumps(dict(requirements=needs,assignment=fit(needs,load(args.inventory),args.margin)),indent=2))
