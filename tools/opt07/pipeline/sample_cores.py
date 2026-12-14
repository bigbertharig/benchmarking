from pathlib import Path
from time import monotonic,sleep,time
import json,os,socket,subprocess
pid=subprocess.check_output(['pgrep','-x','stage'],text=True).strip()
p=Path('/proc')/pid
def read():
    x=(p/'stat').read_text().split()
    return monotonic(),int(x[13])+int(x[14]),int(x[19])
hz=os.sysconf('SC_CLK_TCK')
print(json.dumps(dict(host=socket.gethostname(),online=Path('/sys/devices/system/cpu/online').read_text().strip(),possible=Path('/sys/devices/system/cpu/possible').read_text().strip(),affinity=sorted(os.sched_getaffinity(int(pid))),hz=hz)),flush=True)
last,used,_=read()
for i in range(360):
    sleep(.2)
    try:now,total,n=read()
    except OSError:break
    print("%.3f %.3f %d"%(time(),(total-used)/hz/(now-last),n))
    last,used=now,total
