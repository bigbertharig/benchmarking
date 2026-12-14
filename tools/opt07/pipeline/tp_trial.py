"""Three matched requests per placement, retaining weights and rewinding KV."""
import os
import sys
from pathlib import Path
from decode_trial import run, trial


def repeat(session):
    for _ in range(3):
        session.pos=0
        trial(session)


def threads(name, default):
    value = int(os.environ.get(name, default))
    if not 1 <= value <= 4:
        raise ValueError(f"{name} must be between 1 and 4")
    return value


if __name__=='__main__':
    run(Path(sys.argv[1]).absolute(), repeat, cap=512, threads=threads("TP_PROMPT_THREADS", 2),
        mhz=int(os.environ.get("TP_MHZ","816")), decode_threads=threads("TP_DECODE_THREADS", 4))
