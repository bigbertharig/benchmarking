"""Held-out source edits. Check exact syntax trees, never evaluate generated code."""
import ast, json, time
import probe
from subagent_contract import child_system_prompt, child_task_envelope
from pathlib import Path
EDITS=[
 ('cache','def hit(value): return bool(value)','Treat only None as a miss. Use an identity comparison.','value is not None'),
 ('bound','def valid(i,xs): return 0 <= i <= len(xs)','Reject the end index. Retain the chained comparison.','0 <= i < len(xs)'),
 ('pages','def pages(n,size): return n // size','Round up for a nonnegative n and positive size. Add size and subtract one before floor division.','(n + size - 1) // size'),
 ('suffix','def tail(xs,n): return xs[-n:]','For n=0 return an empty list. Use an inline conditional with n as the condition and keep the slice unchanged.','xs[-n:] if n else []'),
 ('lookup','def port(cfg): return cfg["port"] or 80','Preserve zero. Use dict.get with a default of 80 for a missing key.',"cfg.get('port',80)"),
 ('unique','def names(xs): return list(set(xs))','Keep insertion order using dict.fromkeys inside list.','list(dict.fromkeys(xs))')]
def tree(s):
    return ast.dump(ast.parse(s.strip(),mode='eval'))
def test(port):
    probe.base=f'http://127.0.0.1:{port}'
    model=probe.request('/v1/models')['data'][0]['id']
    slots=probe.request('/slots')
    assert len(slots)==1 and not slots[0]['is_processing']
    rows=[]
    for key,source,goal,expected in EDITS:
        task=f'Patch this Python function. {goal} Return ONLY the replacement expression after return, no markdown, no explanation. Source: {source}'
        start=time.monotonic()
        data=probe.request('/v1/chat/completions',dict(model=model,temperature=0,seed=42,max_tokens=256,
            chat_template_kwargs=dict(enable_thinking=False),messages=[
            dict(role='system',content=child_system_prompt('coding')),
            dict(role='user',content=child_task_envelope(task))]))
        c=data['choices'][0]
        text=c['message'].get('content') or ''
        try:
            passed=tree(text)==tree(expected)
        except (ValueError,SyntaxError,RecursionError):
            passed=False
        rows.append(dict(case=key,ok=passed and c['finish_reason']=='stop',finish=c['finish_reason'],
                         seconds=round(time.monotonic()-start,3),prompt=data['usage']['prompt_tokens'],
                         output=data['usage']['completion_tokens'],answer=text))
    return dict(model=Path(model).name,rows=rows)
if __name__=='__main__':
    # Module-level endpoint belongs to one process.
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(2) as pool:
        data=list(pool.map(test,(11434,11435)))
    Path('edits.json').write_text(json.dumps(data,indent=2))
