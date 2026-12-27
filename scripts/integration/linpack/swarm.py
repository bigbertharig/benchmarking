"""Run Netlib HPL 2.3 from the Pi, one guarded CPU rank per Orange Pi."""
import argparse
import os
import ipaddress
import concurrent.futures
import datetime
import fcntl
import hashlib
import json
import math
from pathlib import Path
import re
import shlex
import subprocess as sp
import sys

ROOT = Path.home() / 'linpack'
PACK = ROOT / 'hpl-arm64.tgz'
SSH = ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=6',
       '-o', 'ServerAliveInterval=5', '-o', 'ServerAliveCountMax=2']


def stage(host, folder):
    check = f'cd {folder} && sha256sum --quiet -c SHA256SUMS'
    probe = ('set -e; test "$(uname -m)" = aarch64; command -v python3 >/dev/null; '
             'ip -4 route get "${SSH_CONNECTION%% *}" | head -1; '
             f'if test -d {folder}; then {check}; echo ready; fi')
    info = sp.check_output(SSH + [host, probe], timeout=20, text=True)
    interface = re.search(r' dev ([\w.-]+)', info).group(1)
    if not info.endswith('ready\n'):
        print('Staging', host, flush=True)
        install = (f'set -e; umask 077; mkdir -p {folder}.partial; cd {folder}.partial; '
                   f'tar xzmf -; sha256sum --quiet -c SHA256SUMS; mv -T {folder}.partial {folder}')
        with PACK.open('rb') as stream:
            sp.run(SSH + [host, install], stdin=stream, timeout=90, check=True)
    return interface


def evaluate(output, count, n, block, rows):
    matches = [line.split() for line in output.splitlines() if re.match(r'^W\S+\s+\d+', line)]
    boards = [json.loads(line[6:]) for line in output.splitlines() if line.startswith('BOARD ')]
    if len(matches) != 1 or len({b['host'] for b in boards}) != count:
        raise ValueError('Missing HPL measurement or board telemetry')
    fields = matches[0]
    if list(map(int, fields[1:5])) != [n, block, rows, count//rows]:
        raise ValueError('Unexpected problem or MPI grid')
    residual = re.search(r'\*N\)=\s+([\d.+Ee-]+)\s+\.+ PASSED', output)
    speed = float(fields[-1])
    if (not residual or not 0 <= float(residual[1]) < 16 or 'FAILED' in output
            or '1 tests completed and passed residual checks' not in output
            or not math.isfinite(speed) or speed <= 0 or any(b['peak_c'] >= 80 for b in boards)):
        raise ValueError('Rejected numerical result or thermal limit')
    return dict(gflops=speed, seconds=float(fields[-2]), residual=float(residual[1]), boards=boards)


def launch(hosts, d, iface, args, rows, log):
    # Hydra manual mode keeps SSH on the controller and MPI traffic on the workers.
    cmd = ['env', 'LD_LIBRARY_PATH='+d+'/lib', 'timeout', '-k', '3', '32',
           'stdbuf', '-oL', d+'/mpiexec.hydra', '-launcher', 'manual', '-iface', iface,
           '-hosts', ','.join(hosts), '-ppn', '1', '-n', str(len(hosts)), '-wdir', d,
           '-envnone', 'python3', d+'/guard.py', str(args.size), str(args.block),
           str(rows), str(len(hosts)//rows), args.test]
    procs = []
    with log.open('w') as out:
        leader = sp.Popen(SSH + [hosts[0], shlex.join(cmd)], stdout=sp.PIPE,
                          stderr=out, stdin=sp.DEVNULL, text=True)
        try:
            for line in leader.stdout:
                if not line.startswith('HYDRA_LAUNCH: '):
                    print(line, end='', file=out, flush=True)
                    continue
                proxy = shlex.split(line.split(': ', 1)[1])
                i = len(procs)
                if (proxy[0] != d+'/hydra_pmi_proxy' or proxy[2].split(':')[0] != hosts[0]
                        or proxy[-2:] != ['--proxy-id', str(i)] or i >= len(hosts)):
                    raise RuntimeError('Unexpected Hydra launch request')
                procs.append(sp.Popen(SSH + [hosts[i], shlex.join(['timeout','-k','3','25'] + proxy)],
                                      stdin=sp.DEVNULL, stdout=out, stderr=out))
            if leader.wait() or len(procs) != len(hosts) or any(p.wait(timeout=10) for p in procs):
                raise RuntimeError('MPI failed. Check the raw log and CPU temperatures.')
        finally:
            for p in procs + [leader]:
                if p.poll() is None:
                    p.terminate()


def smoke(output, test, count):
    boards = [json.loads(line[6:]) for line in output.splitlines() if line.startswith('BOARD ')]
    if len(boards) != count or any(b['peak_c'] >= 80 for b in boards):
        raise ValueError('Missing telemetry or temperature limit')
    patterns = {'stream': r'Solution Validates:', 'hpcg': r'HPCG result is VALID',
                '7zip': r'Round trip verified', 'coremark': r'crcfinal.*0x[0-9a-f]+',
                'latency': r'^\s*8\s+[0-9.]+', 'bandwidth': r'^\s*65536\s+[0-9.]+'}
    if not re.search(patterns[test], output, re.M | re.I):
        raise ValueError('Missing validation result for ' + test)
    if test == 'coremark':
        for key, expected in [('seedcrc','e9f5'), ('crclist','e714'), ('crcmatrix','1fd7'), ('crcstate','8e3a')]:
            if not re.search(key + r'\s*:\s*0x' + expected, output):
                raise ValueError('Incorrect CoreMark checksum ' + key)
    if test == 'coremark' and any('ERROR!' in line and 'at least 10 secs' not in line
                                  for line in output.splitlines()):
        raise ValueError('CoreMark validation error')
    return dict(boards=boards, scope='functional smoke only')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers', required=True, help='Comma-separated worker IDs, e.g. 10,13,14,17')
    parser.add_argument('--size', type=int, default=1024)
    parser.add_argument('--block', type=int, default=64)
    parser.add_argument('--stage-only', action='store_true')
    parser.add_argument('--test', choices=('hpl','stream','coremark','7zip','hpcg','latency','bandwidth'), default='hpl')
    args = parser.parse_args()
    ids = [int(i) for i in args.workers.split(',')]
    if len(set(ids)) != len(ids) or not all(10 <= i <= 254 for i in ids):
        parser.error('Choose unique worker IDs from 10 through 254')
    if not 512 <= args.size <= 3072 or not 16 <= args.block <= 256:
        parser.error('Use N=512..3072 and NB=16..256')
    if args.test != 'hpl' and len(ids) != (2 if args.test in ('latency','bandwidth') else 1):
        parser.error('OSU requires two boards. Other standalone checks use one.')
    prefix = os.environ.get('CPU_WORKER_PREFIX', '10.0.0')
    hosts = [str(ipaddress.IPv4Address(f'{prefix}.{i}')) for i in ids]
    rows = max(i for i in range(1, math.isqrt(len(ids))+1) if len(ids)%i == 0)
    lock = (ROOT/'run.lock').open('a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    digest = hashlib.sha256(PACK.read_bytes()).hexdigest()
    if digest != (ROOT/'hpl-arm64.sha256').read_text().split()[0]:
        sys.exit('Bundle checksum mismatch')
    home = os.environ.get('CPU_WORKER_HOME', str(Path.home()))
    if not re.fullmatch(r'/[a-zA-Z0-9_./-]+', home) or '..' in Path(home).parts:
        parser.error('Invalid CPU_WORKER_HOME')
    d = home+'/.cache/hpl-'+digest[:16]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        interfaces = list(pool.map(lambda host: stage(host, d), hosts))
    if args.stage_only:
        print('Verified', hosts)
        return
    def ready(host):
        check = "cat /sys/class/thermal/thermal_zone0/type /sys/class/thermal/thermal_zone0/temp"
        kind, temp = sp.check_output(SSH+[host,check], timeout=10, text=True).split()
        if kind != 'cpu-thermal' or not 0 < int(temp) <= 65000:
            raise RuntimeError(f'{host} CPU temperature unavailable or above 65 C. Allow cooldown.')
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(ready, hosts))
    if len(set(interfaces)) != 1:
        sys.exit('Workers need a common MPI interface name')
    now = datetime.datetime.now(datetime.timezone.utc)
    folder = ROOT/'results'/now.strftime('%Y%m%dT%H%M%S%fZ')
    folder.mkdir(parents=True)
    log = folder/'hpl.log'
    print(folder, flush=True)
    record = dict(test=args.test, start=now.isoformat(), workers=ids, n=args.size, nb=args.block,
                  grid=[rows,len(ids)//rows], bundle=digest, passed=False)
    try:
        launch(hosts, d, interfaces[0], args, rows, log)
        output = log.read_text()
        if args.test == "hpl":
            record.update(evaluate(output, len(ids), args.size, args.block, rows))
        else:
            record.update(smoke(output, args.test, len(ids)))
        record['passed'] = True
        print(json.dumps(record))
    finally:
        (folder/'result.json').write_text(json.dumps(record, indent=2)+'\n')


if __name__ == '__main__':
    main()
