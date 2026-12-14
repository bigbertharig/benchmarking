"""Translate the verified contiguous byte ranges into stage tensor descriptors."""
from stage import layout
import gguf, json
from pathlib import Path

def specs(layout=layout):
    gg=gguf.GGUFReader(layout['file'])
    seen=set()
    plans=[]
    for p in layout['parts']:
        text=f"{p['first']} {p['limit']}\n"
        offset=0
        for a,b in p['ranges']:
            for t in sorted(gg.tensors,key=lambda t:t.data_offset):
                if not a<=t.data_offset<b:continue
                if t.name in seen or t.data_offset+t.n_bytes>b:raise ValueError(t.name)
                seen.add(t.name)
                x,y=(*t.shape,1)[:2]
                text+=f"{t.name} {int(t.tensor_type)} {x} {y} {offset} {t.n_bytes}\n"
                offset+=int(t.n_bytes)
        if offset!=p['weights']:raise ValueError('range mismatch')
        plans.append(text)
    if len(seen)!=len(gg.tensors):raise ValueError('incomplete layout')
    return plans

def tie_output(layout, manifest):
    """Alias the embedding locally or append its exact bytes to the final stage."""
    if len(manifest)==1:
        return  # The decoder can reuse the local input table.
    first, last=layout["parts"][0],layout["parts"][-1]
    row,=[line.split() for line in manifest[0].splitlines() if line.startswith("token_embd.weight ")]
    offset,size=map(int,row[-2:])
    for a,b in first["ranges"]:
        if offset>=b-a:
            offset-=b-a
            continue
        if a+offset+size>b:
            raise ValueError("fragmented embedding")
        start=a+offset
        break
    else:
        raise ValueError("missing embedding")
    row[0]="output.weight"
    row[-2]=str(last["weights"])
    last["ranges"].append([start,start+size])
    last["weights"]+=size
    last["need"]+=size
    layout["spans"][-1][-1]=last["need"]
    layout["peak"]=max(p["need"] for p in layout["parts"])
    layout["replicated_bytes"]=size
    manifest[-1]+=" ".join(row)+"\n"


if __name__=="__main__":
    print(json.dumps(specs()))
