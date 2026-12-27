"""Match the reference prompt, then check retained conversation and throughput."""
from chat import run, encode, clock
import argparse

def compare(s):
    ids=encode('The capital of France is')
    start=clock()
    prefill=s.prefill(ids,24)
    s.pos=0
    for token in ids:single=s.forward([token])
    s.emit("parity",batch=prefill,single=single,elapsed=clock()-start)
    if single[0]!=12095 or prefill[0]!=single[0] or abs(single[1]-prefill[1])>.3:
        raise ValueError('parity')
    a=s.chat('What is 2 + 2? Reply with just the number.',5,batch=args.batch)
    b=s.chat('Add 3 to that. Number only.',5,True,batch=args.batch)
    s.emit('arithmetic',correct=a.strip()=='4' and b.strip()=='7')
    if a.strip()!='4' or b.strip()!='7':raise ValueError('chat failed')
    if args.recall:
        text='Remember the code word: mango. '+('The road was empty. '*args.recall)+'What was the code word? One word only.'
        reply=s.chat(text,16,batch=args.batch)
        s.emit('recall',correct='mango' in reply.lower())
        if 'mango' not in reply.lower():raise ValueError('recall')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name')
    parser.add_argument('--threads',type=int,choices=[1,2,3,4],default=2)
    parser.add_argument('--decode-threads',type=int,choices=[1,2,3,4])
    parser.add_argument('--batch',type=int,choices=range(1,33),default=2)
    parser.add_argument('--mhz',type=int,choices=(0,648,816,960,1008,1104,1200,1296,1368),default=0,help="0 uses adaptive control, otherwise set an upper bound")
    parser.add_argument('--recall',type=int,default=0)
    args=parser.parse_args()
    run(args.name,compare,threads=args.threads,mhz=args.mhz,decode_threads=args.decode_threads)
