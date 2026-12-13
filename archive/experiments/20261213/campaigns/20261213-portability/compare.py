from pathlib import Path
import json
def generate():
 summary={}
 for f in Path('raw').glob('*/result.json'):
  r=json.loads(f.read_text())
  summary[f.parent.name]=dict(status=r['status'],error=r.get('error'),mismatches=r.get('mismatches'),cost=r.get('cost'))
 Path('counts.json').write_text(json.dumps(summary,indent=1))
