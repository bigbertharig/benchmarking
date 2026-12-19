"""One guarded HPL rank per board. Preserve Hydra's PMI descriptor."""
import json
import tempfile
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time

sensor = next(p / 'temp' for p in Path('/sys/class/thermal').glob('thermal_zone*')
              if (p / 'type').read_text().strip() == 'cpu-thermal')
freq = Path('/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq')


def temperature():
    value = int(sensor.read_text()) / 1000
    if not 0 < value < 120:
        raise ValueError('Invalid CPU sensor')
    return value


if sys.argv[1:] == ["roundtrip"]:
    exe = str(Path.cwd()/"7za")
    with tempfile.TemporaryDirectory() as tmp:
        data = bytes(range(256)) * 1024
        (Path(tmp)/"data").write_bytes(data)
        subprocess.run([exe, "a", "-mmt=1", "-mx=1", "test.7z", "data"], cwd=tmp, check=True)
        decoded = subprocess.check_output([exe, "x", "-mmt=1", "-so", "test.7z"], cwd=tmp)
        if decoded != data:
            sys.exit("Round trip failed")
        print("Round trip verified")
    sys.exit(0)

n, nb, rows, cols = map(int, sys.argv[1:5])
available = int(Path('/proc/meminfo').read_text().split('MemAvailable:')[1].split()[0]) * 1024
if n*n*8 > available/2 or temperature() > 65:
    sys.exit('Insufficient memory or CPU above 65 C')
params = ['HPLinpack benchmark input file', 'University of Tennessee', 'HPL.out',
          6, 1, n, 1, nb, 0, 1, rows, cols, 16.0, 1, 2, 1, 4, 1, 2, 1, 2,
          1, 1, 1, 1, 2, 64, 0, 0, 1, 8]
Path('HPL.dat').write_text('\n'.join(map(str, params)) + '\n')
os.environ.update(OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1',
                  OPENBLAS_CORETYPE='CORTEXA53', UCX_TLS='tcp,self,sm',
                  LD_LIBRARY_PATH=str(Path.cwd() / 'lib'))
start = time.monotonic()
samples = []
test = sys.argv[5]
commands = {
    "hpl": ["./xhpl"],
    "hpcg": ["./xhpcg"],
    "stream": ["./stream"],
    "coremark": ["./coremark", "0", "0", "0x66", "1000", "7", "1", "2000"],
    "7zip": [sys.executable, __file__, "roundtrip"],
    "latency": ["./osu_latency", "-m", "8:8", "-x", "2", "-i", "10"],
    "bandwidth": ["./osu_bw", "-m", "65536:65536", "-x", "1", "-i", "3", "-W", "4"],
}
if test == "hpcg":
    Path('hpcg.dat').write_text("HPCG benchmark input file\nSandia and UTK\n16 16 16\n0\n")
old = set(Path.cwd().glob("HPCG*.txt"))
child = subprocess.Popen(commands[test], start_new_session=True, close_fds=False)


def stop(*args):
    if child.poll() is None:
        os.killpg(child.pid, signal.SIGKILL)


for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
    signal.signal(sig, stop)
try:
    while child.poll() is None:
        elapsed = time.monotonic() - start
        temp = temperature()
        samples.append((elapsed, temp, int(freq.read_text()) if freq.exists() else None))
        if temp >= 80 or elapsed > 12:
            raise RuntimeError('CPU reached 80 C or exceeded 12 seconds')
        time.sleep(.25)
finally:
    stop()
    child.wait()
    if samples:
        print('BOARD', json.dumps(dict(host=socket.gethostname(), peak_c=max(s[1] for s in samples),
              samples=len(samples), start_c=samples[0][1], end_c=samples[-1][1])), flush=True)
if test == "hpcg":
    for report in set(Path.cwd().glob("HPCG*.txt")) - old:
        print(report.read_text())
sys.exit(child.returncode)
