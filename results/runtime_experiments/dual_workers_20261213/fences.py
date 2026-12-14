"""Counterfactual only. Never substitute these counts for strict scores."""
import collections
import json
import re
from pathlib import Path
from verify import CASES

def run():
    groups=collections.defaultdict(collections.Counter)
    for line in Path('small.jsonl').read_text().splitlines():
        batch=json.loads(line)
        for row in batch['rows']:
            if row['model']!='7':
                continue
            counts=groups[batch['policy']]
            counts['total']+=1
            match=re.fullmatch(r"\s*```(?:json)?[ \t]*\n(.*?)\n```\s*",row['answer'],re.S)
            if not match:
                continue
            counts['single_fence']+=1
            try:
                value=json.loads(match[1])
            except ValueError:
                continue
            counts['json']+=1
            expected={'answer':CASES[row['case']][1]}
            if row['finish']=='stop' and json.dumps(value,sort_keys=True)==json.dumps(expected,sort_keys=True):
                counts['correct']+=1
    for k,v in groups.items():
        print(k,dict(v))

if __name__=='__main__':
    run()
