"""Three matched requests per placement, retaining weights and rewinding KV."""
import os
import sys
from pathlib import Path
from decode_trial import run, trial


def repeat(session):
    for _ in range(3):
        session.pos=0
        trial(session)


if __name__=='__main__':
    run(Path(sys.argv[1]).absolute(), repeat, cap=512, threads=2, mhz=int(os.environ.get("TP_MHZ","816")), decode_threads=4)
