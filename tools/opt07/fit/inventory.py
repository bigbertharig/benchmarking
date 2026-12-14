"""Read GGUF geometry without running a model. Pass one file per model directory."""
from pathlib import Path
import json
import re
import sys
import gguf


def inventory(path):
    reader=gguf.GGUFReader(str(path))
    arch=reader.fields["general.architecture"].contents()
    info={k[len(arch)+1:]:v.contents() for k,v in reader.fields.items()
          if k.startswith(arch+".") and len(v.data)<4}
    info.update(name=reader.fields["general.name"].contents(),arch=arch,
                bytes=path.stat().st_size,file=str(path.resolve()))
    layers=[0]*info["block_count"]
    other={}
    for tensor in reader.tensors:
        match=re.match(r"blk\.(\d+)\.",tensor.name)
        if match:
            layers[int(match[1])]+=tensor.n_bytes
        else:
            other[tensor.name]=tensor.n_bytes
    info.update(layers=layers,other=other,total_params=sum(int(t.n_elements) for t in reader.tensors),
                end=max(t.data_offset+t.n_bytes for t in reader.tensors))
    if info["end"]>info["bytes"] or not all(layers):
        raise ValueError("truncated or incomplete model")
    return info


if __name__=="__main__":
    for arg in sys.argv[1:]:
        path=Path(arg)
        out=Path(path.parent.name+".json")
        info=inventory(path)
        with out.open("x") as stream:
            json.dump(info,stream,indent=2,default=int)
        print(out,info["total_params"],info["bytes"])
