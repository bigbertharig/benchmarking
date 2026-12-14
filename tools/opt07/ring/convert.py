"""Build rank-local tied-output Qwen3 dense shards from a GGUF, offline."""
import argparse
from contextlib import ExitStack
from pathlib import Path
import hashlib
import json
import struct
import time

import gguf
import numpy as np

Q = 64
BLOCK = np.dtype([("scale", "<f4"), ("w", "i1", Q)])


def pack(w):
    x = np.ascontiguousarray(w, dtype=np.float32).reshape(len(w), -1, Q)
    if not np.isfinite(x).all():
        raise ValueError("nonfinite checkpoint")
    result = np.empty(x.shape[:2], dtype=BLOCK)
    scale = np.abs(x).max(axis=2) / 127
    scale[scale == 0] = 1
    result["scale"] = scale
    result["w"] = np.rint(x / scale[:, :, None]).clip(-127, 127).astype(np.int8)
    return result


def convert(path, folder, sizes):
    start = time.time()
    folder.mkdir(exist_ok=False)
    with path.open("rb") as f:
        source = hashlib.file_digest(f, "sha256").hexdigest()
    r = gguf.GGUFReader(str(path))
    t = {a.name: a for a in r.tensors}
    def field(k):
        return r.fields["qwen3."+k].contents()
    if r.fields["general.architecture"].contents() != "qwen3" or "output.weight" in t:
        raise ValueError("requires dense Qwen3 GGUF with tied embeddings")
    d, ff, layers, heads, kv, h, vh = [int(field(k)) for k in (
        "embedding_length", "feed_forward_length", "block_count", "attention.head_count",
        "attention.head_count_kv", "attention.key_length", "attention.value_length")]
    vocab = int(t["token_embd.weight"].shape[1])
    eps, base = float(field("attention.layer_norm_rms_epsilon")), float(field("rope.freq_base"))
    if h != vh or h % 2 or heads % kv or d % Q or any(
            n not in (1,2,4,8) or kv % n or vocab % n or ff % (n*Q) or heads*h % (n*Q)
            for n in sizes):
        raise ValueError("unsupported sharding geometry")
    info = dict(sha256=source, name=path.name, started=start, geometry=[d,ff,layers,heads,kv,h,vocab],
                eps=eps, rope=base, sizes=sizes)
    print(json.dumps(info), flush=True)
    used = set()
    with ExitStack() as stack:
        streams = {}
        for n in sizes:
            streams[n] = []
            for i in range(n):
                out = stack.enter_context((folder/f"{n}-{i}.bin").open("xb", buffering=2**20))
                out.write(struct.pack("<8s9I2f", b"CPURING1", n,i,d,ff,layers,heads,kv,h,vocab,eps,base))
                streams[n].append(out)
        def emit(name, rows, cols=0, axis=0):
            key = name+".weight"
            a = t[key]
            used.add(key)
            if tuple(a.shape) != ((cols,rows) if cols else (rows,)):
                raise ValueError((key,a.shape,rows,cols))
            if not cols:
                data = np.asarray(gguf.dequantize(a.data,a.tensor_type),dtype="<f4").tobytes()
                for outs in streams.values():
                    for out in outs:
                        out.write(data)
                return
            for first in range(0,rows,512):
                data = pack(gguf.dequantize(a.data[first:first+512], a.tensor_type))
                for n, outs in streams.items():
                    if axis == 0:
                        chunk = rows//n
                        for rank in range(first//chunk,(first+len(data)-1)//chunk+1):
                            lo=max(0,rank*chunk-first)
                            outs[rank].write(data[lo:(rank+1)*chunk-first].tobytes())
                    else:
                        for out, part in zip(outs,np.split(data,n,axis=1)):
                            out.write(part.tobytes())
        emit("token_embd",vocab,d)
        emit("output_norm",d)
        for i in range(layers):
            b = f"blk.{i}."
            for k, length in (("attn_norm",d),("attn_q_norm",h),("attn_k_norm",h),("ffn_norm",d)):
                emit(b+k,length)
            emit(b+"attn_q",heads*h,d)
            emit(b+"attn_k",kv*h,d)
            emit(b+"attn_v",kv*h,d)
            emit(b+"attn_output",d,heads*h,1)
            emit(b+"ffn_gate",ff,d)
            emit(b+"ffn_up",ff,d)
            emit(b+"ffn_down",d,ff,1)
            print("layer",i+1,round(time.time()-start,1),flush=True)
        if used != set(t):
            raise ValueError(sorted(set(t)-used))
    info["files"]={}
    for f in sorted(folder.glob("*.bin")):
        with f.open("rb") as handle:
            info["files"][f.name]=[f.stat().st_size, hashlib.file_digest(handle,"sha256").hexdigest()]
    info["finished"]=time.time()
    (folder/"manifest.json").write_text(json.dumps(info,indent=2)+"\n")


if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("gguf",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("ranks",type=int,nargs="+")
    args=p.parse_args()
    convert(args.gguf,args.out,args.ranks)
