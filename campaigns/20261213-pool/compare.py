import json
from pathlib import Path
def generate():
 r=json.loads(Path('raw/pool64/result.json').read_text())
 Path('counts.json').write_text(json.dumps(dict(steps=len(r['steps']),races=len(r['races']),bank=len(r['checks']),mismatches=r['mismatches'])))
