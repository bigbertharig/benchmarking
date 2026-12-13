from placement import *
cards=inventory()
(root/'example-capacity.json').write_text(json.dumps(cards,indent=2)+'\n')
out={}
for name in load(root/'queue.json'):
    p=root/'receipts'/(name+'.json')
    if not p.exists() or load(p)['status']!='pass':continue
    needs=list(requirements(name))
    fit0=fit(needs,cards,0)
    assert fit0==fit(needs,cards[::-1],0)
    assert len(set(fit0.values()))==len(needs)
    for bad in (cards+[cards[0]],[],[dict(c,free_mib=0) for c in cards],
                [dict(c,backend='other') for c in cards]):
        try:fit(needs,bad,0)
        except ValueError:pass
        else:raise RuntimeError('Invalid inventory admitted')
    try:fit(needs,cards,256);room=True
    except ValueError:room=False
    out[name]=dict(roles=len(needs),fits_capacity_plus_256=room)
print(json.dumps(out))
(root/'fit-checks.json').write_text(json.dumps(out,indent=2)+'\n')
