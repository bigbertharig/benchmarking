"""Hold native tensor bytes in private memory until every worker has reported."""
import ctypes as ct
import json
import mmap
import os
from pathlib import Path
import select
import sys
import array
import time
import zlib

cfg = json.loads(sys.argv[1])
clock = time.monotonic
start = clock()
zones = {(x / "type").read_text().strip(): x / "temp"
         for x in Path("/sys/class/thermal").glob("thermal_zone*")}
mi = 1024**2


def memory():
    return {line.split(":")[0]: int(line.split()[1])*1024
            for line in Path("/proc/meminfo").read_text().splitlines() if ":" in line}


def say(event, **kw):
    print(json.dumps(dict(event=event, seconds=round(clock()-start, 2), **kw)), flush=True)


def check():
    global peak, minimum
    temps = [int(zones[t].read_text())/1000 for t in ("cpu-thermal", "gpu-thermal")]
    data = memory()
    peak = max(peak, *temps)
    minimum = min(minimum, data["MemAvailable"])
    if (min(temps)<10 or max(temps)>=75 or abs(temps[0]-temps[1])>20
            or data["MemAvailable"] < 192*mi or data["SwapFree"] + 16*mi < before["SwapFree"]):
        raise RuntimeError((temps, data["MemAvailable"], data["SwapFree"]))
    return max(temps)


def resident(buf):
    # On anonymous mappings mincore reports residency without faulting pages in.
    ptr = ct.c_void_p(ct.addressof(ct.c_char.from_buffer(buf)))
    count = (len(buf)+mmap.PAGESIZE-1)//mmap.PAGESIZE
    bits = (ct.c_ubyte*count)()
    libc = ct.CDLL(None, use_errno=True)
    if libc.mincore(ptr, ct.c_size_t(len(buf)), bits):
        raise OSError(ct.get_errno())
    with open("/proc/self/pagemap","rb",buffering=0) as pm:
        pm.seek(ptr.value//mmap.PAGESIZE*8)
        entries = array.array("Q")
        entries.fromfile(pm,count)
    if any(entry >> 62 != 2 for entry in entries):
        raise RuntimeError("absent or swapped model page")
    return sum(x & 1 for x in bits), count


if os.uname().nodename != cfg["host"]:
    raise RuntimeError("unexpected worker")
before = memory()
if before["MemAvailable"] < cfg["need"] + cfg["headroom_mib"]*mi:
    raise ValueError("insufficient memory for planned shard")
minimum = before["MemAvailable"]
peak = 0
say("start", temp=check(), available=minimum, swap=before["SwapFree"])
deadline = clock()+45
while check()>60:
    if clock()>deadline:
        raise RuntimeError("no cooldown")
    time.sleep(1)
with open(cfg["file"], "rb", buffering=0) as f, mmap.mmap(
        -1, cfg["need"], flags=mmap.MAP_PRIVATE | mmap.MAP_ANONYMOUS) as buf:
    if os.fstat(f.fileno()).st_size != cfg["size"]:
        raise ValueError("file length changed")
    done = crc = mark = 0
    for a,b in cfg["ranges"]:
        f.seek(a)
        remaining = b-a
        drop = a
        while remaining:
            with memoryview(buf)[done:done+min(mi,remaining)] as view:
                if f.readinto(view) != len(view):
                    raise IOError("short model read")
                crc = zlib.crc32(view,crc)
                done += len(view)
                remaining -= len(view)
            # Avoid retaining a second copy in the local NFS client page cache.
            if f.tell()-drop >= 8*mi or not remaining:
                os.posix_fadvise(f.fileno(),drop,f.tell()-drop,os.POSIX_FADV_DONTNEED)
                drop = f.tell()
            temp = check()
            if done>=mark:
                say("progress", loaded=done, temp=temp, headroom=minimum)
                mark = done+128*mi
            if select.select([sys.stdin],[],[],0)[0]:
                raise RuntimeError("controller stopped")
            time.sleep(.065 if temp<62 else .45)
    if done != cfg["weights"]:
        raise ValueError("wrong tensor byte count")
    # Physically allocate a blank KV reserve in addition to the real tensor data.
    for i in range(done,len(buf),mmap.PAGESIZE):
        buf[i]=1
    if len(buf)>done:
        buf[-1]=1
    check()
    say("ready", crc=crc, loaded=done, peak=peak)
    deadline = clock()+850
    while clock()<deadline:
        check()
        if select.select([sys.stdin],[],[],1)[0]:
            cmd = sys.stdin.readline().strip()
            if cmd=="measure":
                present,total=resident(buf)
                check()
                vm_swap = next(int(l.split()[1])*1024 for l in Path("/proc/self/status").read_text().splitlines() if l.startswith("VmSwap:"))
                say("resident", present=present, pages=total, peak=peak, process_swap=vm_swap,
                    swap=memory()["SwapFree"], min_available=minimum)
            elif cmd=="done":
                break
            else:
                raise RuntimeError("controller disconnected")
    else:
        raise TimeoutError("barrier")
say("closed")
