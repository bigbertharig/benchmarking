"""Compare the imported model library and shared GGUF files without editing the registry."""
from pathlib import Path
import csv
import json
import re
import sys


def parts(root, name):
    src = Path(name)
    if src.is_absolute():
        src = Path(*src.parts[-2:])
    path = (root/src).resolve()
    if not path.is_relative_to(root):
        raise ValueError(name)
    match = re.fullmatch(r'(.+)-(\d{5})-of-(\d{5})\.gguf', path.name)
    if not match:
        return [path]
    stem, _, total = match.groups()
    return [path.with_name(f"{stem}-{i:05d}-of-{total}.gguf") for i in range(1,int(total)+1)]


def scan(registry, root):
    records=[]
    for model, entry in registry['models'].items():
        files=parts(root,entry['gguf'])
        declared=entry.get('model_size_bytes')
        side=entry.get('ngram_size_bytes',0)
        missing=[f.name for f in files if not f.is_file()]
        observed=None if missing else sum(f.stat().st_size for f in files)
        if missing:
            state='not in shared archive'
        elif not declared:
            state='missing library size'
        elif observed==declared:
            state='size matches'
        elif len(files)>1 and observed==declared+side:
            state='split total matches model plus ngram'
        else:
            state='review sizes'
        records.append(dict(model=model,status=entry['status'],model_size_bytes=declared,
                            ngram_size_bytes=side,gguf_parts=len(files),archive_bytes=observed,
                            gib=round(observed/2**30,3) if observed else None,check=state,
                            path=entry['gguf']))
    return sorted(records,key=lambda r:r['archive_bytes'] or r['model_size_bytes'] or 0)


if __name__=='__main__':
    library,root,dest=map(Path,sys.argv[1:])
    records=scan(json.loads(library.read_text())['registry'],root.resolve())
    with dest.open('w',newline='') as f:
        out=csv.DictWriter(f,fieldnames=list(records[0]))
        out.writeheader()
        out.writerows(records)
    for r in records:
        if r['check']!='size matches' or r['status']=='invalid':
            print(r['model'],r['status'],r['check'],r['archive_bytes'])
    print(len(records),'records')
