"""Match the warm GPU request, measuring eleven decode intervals after prefill."""
import sys, json
from pathlib import Path
from chat import run, clock, decode, layout


def trial(session):
    prompt = [785, 6722, 315, 9625, 374]
    session.emit("request", model=layout["file"], prompt=prompt)
    forced = None
    if len(sys.argv)>2:
        forced = json.loads(Path(sys.argv[2]).read_text())
        if len(forced)!=12 or not all(isinstance(t,int) and 0<=t<session.geometry[-1] for t in forced):
            raise ValueError("invalid token history")
    start = clock()
    token, score = session.forward(prompt)
    first = clock()
    tokens = [token]
    logits = [score]
    for i in range(11):
        token, score = session.forward([forced[i] if forced else token])
        tokens.append(token)
        logits.append(score)
    elapsed = clock() - first
    session.emit("reply", ids=tokens, forced=forced, text=None if forced else decode(tokens), logits=logits,
                 ttft_s=first-start, decode_s=elapsed, tps=11/elapsed)


if __name__ == "__main__":
    run(Path(sys.argv[1]).absolute(), trial, cap=512, threads=2, mhz=816, decode_threads=4)
