"""Check local Pi evidence and handoff links without running a GPU job."""
import json, re, subprocess, urllib.parse
from pathlib import Path

base = Path(__file__).resolve().parent
paths = [base/'README.md', base/'RESULTS.md', base/'REPORT-20261213.md', base/'HISTORY.md']
paths += list((base/'project').glob('*.md'))
campaigns = sorted((base/'campaigns').glob('20261213-*'))
count=0
for directory in campaigns:
    if directory.name=='20261213-discovery':
        subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'],cwd=directory,check=True)
        subprocess.run(['python3','-B','check_controller.py'],cwd=directory,check=True)
        paths.append(directory/'README.md')
        continue
    receipt=json.loads((directory/'terminal.json').read_text())
    if directory.name=='20261213-depth':
        validation=json.loads((directory/'validation.json').read_text())
        assert receipt['exit']==2 and receipt['restoration']=='restored' and validation['validation_exit']==0
        subprocess.run(['python3','-B','validate.py'],cwd=directory,check=True)
    elif directory.name=='20261213-paired':
        assert receipt['restoration']=='held' and receipt['exit']==1 and not receipt['error']
    else:
        assert receipt['restoration']=='restored' and receipt['exit']==0
    assert set(receipt['results'].values())=={'pass'}
    subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'],cwd=directory,check=True)
    paths.append(directory/'README.md')
    print(directory.name,len(receipt['results']),'cases, checksums verified')
for path in paths:
    for target in re.findall(r'\]\(([^)]+)\)',path.read_text(errors='strict')):
        ref=urllib.parse.urlsplit(target)
        if ref.scheme or not ref.path:continue
        resolved=(path.parent/urllib.parse.unquote(ref.path)).resolve()
        if not resolved.exists():raise FileNotFoundError(str(path)+' -> '+target)
        count+=1
print('Checked',count,'local links in',len(paths),'documents')
