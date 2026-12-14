import ast, json, urllib.request
from pathlib import Path



CASES=[
 ('strip','expr','Remove leading and trailing whitespace from string raw using strip.','raw.strip()'),
 ('default','expr','Read key "limit" from opts with default 10, preserving zero. Use dict.get.',"opts.get('limit',10)"),
 ('index','expr','For a list rows and integer k return the chained comparison for a valid nonnegative index starting with 0.','0 <= k < len(rows)'),
 ('sort','expr','Return a new descending sorted list of numbers from values using sorted and reverse.','sorted(values, reverse=True)'),
 ('merge','expr','Merge dictionaries base and override using Python 3.10 union, with override winning.','base | override'),
 ('safe','expr','Use an inline conditional to return total / count if count is truthy, else 0.','total / count if count else 0'),
 ('version','json','Extract the integer default and CLI option from parser.add_argument("--jobs",type=int,default=3). Keys: flag, default.',{'flag':'--jobs','default':3}),
 ('tests','json','Count outcomes in PASS PASS FAIL SKIP FAIL PASS. Keys: passed, failed, skipped. Use integers.',dict(passed=3,failed=2,skipped=1)),
 ('retry','json','Final failed job IDs as a sorted array under key failed. Events oldest first: x FAIL, y PASS, z FAIL, x PASS, y FAIL.',dict(failed=['y','z'])),
 ('config','json','Given defaults {port:80,debug:true} and overrides {debug:false}, return final port and debug as integer and boolean.',dict(port=80,debug=False)),
 ('files','json','Extract the filenames with status M only, preserving order. Key modified, array of strings. M lib.py, A test.py, D old.py, M docs.md.',dict(modified=['lib.py','docs.md'])),
 ('range','json','Identify the bad line number as integer under key line. The function must preserve False. 1 def read(v): 2     return v or None',dict(line=2))]
def evaluate(kind,answer,target):
    try:
        if kind=='expr':
            tree=lambda s:ast.dump(ast.parse(s,mode='eval'))
            return tree(answer)==tree(target)
        obj=json.loads(answer)
        if not isinstance(obj,dict):return False
        return json.dumps(obj,sort_keys=True)==json.dumps(target,sort_keys=True)
    except (ValueError, SyntaxError, RecursionError):return False

HELD=[
 ('casefold','expr','Normalize username with the Python casefold method.','username.casefold()'),
 ('count','expr','Count nonempty names in names using sum of a generator of bool(name) for name in names.','sum(bool(name) for name in names)'),
 ('slice','expr','Return the first n elements of items using a slice with implicit start.','items[:n]'),
 ('none','expr','Test that token is not None using Python identity.','token is not None'),
 ('timeout','json','Extract integer timeout and boolean retry from this config: timeout=25 retry=false. Use keys timeout and retry.',dict(timeout=25,retry=False)),
 ('status','json','List failed checks under key failures in input order. lint OK, types FAIL, tests OK, docs FAIL.',dict(failures=['types','docs'])),
 ('oldest','json','Sorted job names still running in array running. Events in time order: cat start, dog start, cat stop, owl start.',dict(running=['dog','owl'])),
 ('values','json','Read max_workers=6 and mode=fast into an object with keys max_workers (integer) and mode (string).',dict(max_workers=6,mode='fast'))]

if __name__ == '__main__':
    rows = [json.loads(line) for line in Path('cases.jsonl').read_text().splitlines()]
    assert len(rows) == 104
    for model in sorted({row['model'] for row in rows}):
        for group in ('default','wording','exact','control','held'):
            subset = [row for row in rows if row['model']==model and row['group']==group]
            tasks = HELD if group in ('control','held') else CASES
            assert sorted(row['case'] for row in subset)==sorted(k for k,*_ in tasks)
            for name,kind,goal,want in tasks:
                row=next(x for x in subset if x['case']==name)
                passed=(row.get('accepted',True) and row.get('finish','stop')=='stop'
                        and evaluate(kind,row['answer'],want))
                assert passed==row['passed']
                assert row.get('output',0)<=256 and row.get('prompt',0)<=3840
            print(model[:8],group,sum(r['passed'] for r in subset),len(subset))
    live=json.loads(Path('live.json').read_text())
    assert len(live)==2 and all(r['roster_stable'] and r['exit_code']==0 for r in live)
    answers={r['result_format']:r['answer'] for r in live}
    assert evaluate('expr',answers['python_expression'],'cached is not None')
    assert evaluate('json',answers['json_object'],dict(port=8181,debug=False))
