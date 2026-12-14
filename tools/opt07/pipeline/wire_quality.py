"""Paired next-token smoke checks. Only use with the tested Qwen tokenizer."""
import csv
import json
from pathlib import Path
import sys

CASES=[
    ("The capital of Japan is"," Tokyo"),
    ("The opposite of hot is"," cold"),
    ("The largest planet in our solar system is"," Jupiter"),
    ("The chemical symbol for gold is"," Au"),
    ("Monday, Tuesday, Wednesday,"," Thursday"),
    ("The color of a clear daytime sky is"," blue"),
    ("The first month of the year is"," January"),
    ("The square root of 81 is ","9"),
    ("Code word: orange. Repeat the code word:"," orange"),
    ("Alice chose red. Bob chose green. Alice chose"," red"),
    ("Complete: 2, 4, 6, ","8"),
    ("A triangle has three sides. A square has"," four"),
]
MODES=["fp32-pool","q8-fused","q4-fused"]


def probe(session):
    from chat import encode,decode
    for i,(prompt,answer) in enumerate(CASES):
        tokens=encode(prompt)
        target=encode(answer)
        if len(target)!=1 or encode(prompt+answer)!=tokens+target:
            raise ValueError("ambiguous token boundary: "+prompt)
        for mode in MODES[i%3:]+MODES[:i%3]:
            session.pos=0
            session.wire=mode
            pred,score=session.forward(tokens)
            session.emit("probe",case=i,mode=mode,expected=target[0],pred=pred,
                         answer=decode([pred]),score=score)


def summarize(folder):
    log=[json.loads(line) for line in (folder/"events.jsonl").read_text().splitlines()]
    if json.loads((folder/"receipt.json").read_text())["exit_code"] or log[-1].get("codes")!=[0]*4:
        raise ValueError("failed session")
    samples=[row for row in log if row["event"]=="probe"]
    if len(samples)!=len(CASES)*len(MODES):raise ValueError("incomplete probe")
    writer=csv.writer(sys.stdout,lineterminator="\n")
    writer.writerow(["prompt","expected"]+MODES)
    for i,(prompt,answer) in enumerate(CASES):
        rows={s["mode"]:s for s in samples if s["case"]==i}
        if set(rows)!=set(MODES) or len(set(r["expected"] for r in rows.values()))!=1:
            raise ValueError("missing or inconsistent mode")
        writer.writerow([prompt,answer]+[rows[m]["answer"] for m in MODES])
    for m in MODES:
        print(m,sum(s["pred"]==s["expected"] for s in samples if s["mode"]==m),
              "of",len(CASES),file=sys.stderr)


if __name__=="__main__":
    folder=Path(sys.argv[1]).absolute()
    if len(sys.argv)>2 and sys.argv[2]=="--report":
        summarize(folder)
    else:
        from chat import hosts,run
        if len(hosts)!=4 or {"worker-15","worker-16"}.intersection(hosts):
            raise ValueError("check roster")
        run(folder,probe,cap=512,threads=4,decode_threads=4,mhz=648)
