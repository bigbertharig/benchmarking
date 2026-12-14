"""Three matched requests per placement, retaining weights and rewinding KV."""
import os
import sys
from pathlib import Path
from decode_trial import run, trial


def repeat(session):
    for _ in range(3):
        session.pos=0
        trial(session)
    if os.environ.get("TP_CHAT")=="1":
        session.emit("chat_start")
        a=session.chat("What is 2 + 2? Reply with just the number.",5,batch=2)
        b=session.chat("Add 3 to that. Number only.",5,True,batch=2)
        session.emit("chat_check",passed=[a.strip(),b.strip()]==["4","7"])


def threads(name, default):
    value = int(os.environ.get(name, default))
    if not 1 <= value <= 4:
        raise ValueError(f"{name} must be between 1 and 4")
    return value


if __name__=='__main__':
    run(Path(sys.argv[1]).absolute(), repeat, cap=512, threads=threads("TP_PROMPT_THREADS", 2),
        mhz=int(os.environ.get("TP_MHZ","816")), decode_threads=threads("TP_DECODE_THREADS", 4))
