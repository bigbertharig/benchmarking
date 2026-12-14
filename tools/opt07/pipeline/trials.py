"""Deterministic checks on real model outputs and retained chat history."""
from chat import run, encode, clock
import sys

def test(s):
    ids=encode('The capital of France is')
    batch=s.prefill(ids,24)
    s.pos=0
    for token in ids:single=s.forward([token])
    s.emit("parity",batch=batch,single=single)
    if batch[0]!=single[0] or abs(batch[1]-single[1])>.3:raise ValueError('batch mismatch')
    a=s.chat('What is 2 + 2? Reply with just the number.',5)
    b=s.chat('Add 3 to that. Number only.',5,True)
    s.emit('arithmetic',correct=a.strip()=='4' and b.strip()=='7')
    if a.strip()!='4' or b.strip()!='7': raise ValueError('unexpected chat')
    text='Remember the code word: mango. '+('The road was empty. '*21)+'What was the code word? One word only.'
    reply=s.chat(text,16,batch=16)
    s.emit('recall',correct='mango' in reply.lower())
    if 'mango' not in reply.lower():raise ValueError('recall')

if __name__=='__main__':run(sys.argv[1],test)
