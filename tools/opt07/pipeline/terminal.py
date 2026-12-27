"""Private foreground terminal. Prompt and completion content stay out of result files."""
from chat import run, decode, time
import argparse

def terminal(s):
    emit=s.emit
    answer=[]
    printed=''
    def stream(event,**kw):
        nonlocal printed
        if event=='prompt':
            answer.clear()
            printed=''
            print('Assistant> ',end='',flush=True)
        if event=='token':
            from chat import stop
            if kw['id'] not in stop:
                answer.append(kw['id'])
                current=decode(answer).rstrip('\ufffd')
                print(current[len(printed):],end='',flush=True)
                printed=current
        if event=='reply':
            print(f"\n{kw['context']} tokens in cache, first token {kw['ttft']:.1f}s, total {kw['elapsed']:.1f}s")
        if event in ('reply','step','batch'):
            import json
            metrics={k:v for k,v in kw.items() if k not in ('text','ids')}
            with (s.folder/'metrics.jsonl').open('a') as f:print(json.dumps(dict(event=event,**metrics)),file=f)
    s.emit=stream
    print('Use /reset for a new conversation or /quit to release workers.')
    while True:
        try:prompt=input('You> ').strip()
        except EOFError:break
        if prompt=='/quit':break
        if prompt=='/reset':
            s.pos=0
            continue
        if prompt:
            try:s.chat(prompt,args.tokens,s.pos>0,batch=args.batch)
            except ValueError as exc:print(exc)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--tokens',type=int,default=32)
    parser.add_argument('--context',type=int,default=4096)
    parser.add_argument('--threads',type=int,choices=[1,2,3,4],default=2)
    parser.add_argument('--decode-threads',type=int,choices=[1,2,3,4],default=4)
    parser.add_argument('--mhz',type=int,choices=(0,648,816,960,1008,1104,1200,1296,1368),default=0,help="0 uses adaptive control, otherwise set an upper bound")
    parser.add_argument('--batch',type=int,choices=range(1,33),default=2)
    args=parser.parse_args()
    if not 1<=args.tokens<=args.context<=8192:parser.error('invalid context or reply length')
    run('interactive-'+str(time.time_ns()),terminal,args.context,args.threads,args.mhz,args.decode_threads)
