"""Compare modes on one resident model, with matched and free histories."""
import sys
from pathlib import Path
from chat import run, clock, layout, WIRE_MODES, hosts as session_hosts

PROMPT=[785,6722,315,9625,374]


def request(session, mode, round_id, forced=None):
    session.wire=mode
    session.pos=0
    session.emit("request",mode=mode,round=round_id,prompt=PROMPT,model=Path(layout["file"]).name)
    start=clock()
    token,score=session.forward(PROMPT)
    first=clock()
    ids,scores=[token],[score]
    for i in range(11):
        token,score=session.forward([forced[i] if forced else token])
        ids.append(token)
        scores.append(score)
    elapsed=clock()-first
    session.emit("reply",mode=mode,round=round_id,forced=forced,ids=ids,logits=scores,
                 ttft_s=first-start,decode_s=elapsed,tps=11/elapsed)
    return ids


def sweep(session):
    if not any(len(g)>1 for g in session.groups):
        raise ValueError("select a parallel plan")
    # Independent free runs before three counterbalanced matched rounds.
    modes=sys.argv[2:] or list(WIRE_MODES)
    if modes[0]!="fp32" or not set(modes)<=set(WIRE_MODES) or len(set(modes))!=len(modes):
        raise ValueError("begin with fp32 and select unique modes")
    ref=None
    for i in range(4):
        order=modes[i//2:]+modes[:i//2]
        if i%2:order=order[::-1]
        for mode in order:
            ids=request(session,mode,i,ref if i else None)
            if not i and mode=="fp32":ref=ids


if __name__=='__main__':
    if {'worker-15','worker-16'}.intersection(session_hosts):
        raise ValueError("excluded worker")
    run(Path(sys.argv[1]).absolute(),sweep,cap=512,threads=4,mhz=648,decode_threads=4)
