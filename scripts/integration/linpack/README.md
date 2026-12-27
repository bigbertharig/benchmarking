# Site-specific CPU swarm smoke tests

## Current thermal endurance test

From the Pi Gateway checkout run `python3 tools/cpu_workers.py bench 10 15 --seconds 60`. See `~/llm-gateway/docs/CPU_WORKER_SETUP.md` for the shared adaptive policy. Both thermal entry points delegate to the installed worker service. The standalone functional checks below retain their short time limits and do not set clocks.

This runner is retained for one measured Raspberry Pi/Orange Pi deployment. It
contains fixed subnet, SSH-account, architecture, sensor and staging-path
assumptions in `swarm.py`; it is evidence tooling, not portable worker
onboarding. No GPU lease or system package installation is needed. Pick idle
workers. This standalone test does not reserve Gateway worker slots.

## Run from the controller

```sh
cd ~/benchmarking/scripts/integration/linpack
python3 swarm.py --workers 10,12 --stage-only
python3 swarm.py --workers 10,12 --test hpl --size 768
python3 swarm.py --workers 10 --test stream
python3 swarm.py --workers 12 --test hpcg
python3 swarm.py --workers 10 --test coremark
python3 swarm.py --workers 10 --test 7zip
python3 swarm.py --workers 10,12 --test latency
python3 swarm.py --workers 10,12 --test bandwidth
```

Each command is independent. HPL accepts one or more boards. The OSU tests
use two. Other checks use one. The default HPL problem is N=1024, NB=64.
The runner uses the most nearly square process grid with rows <= columns.
It never drops an unavailable worker to obtain a result.

To add a board to this recorded deployment, supply its last IP octet in
`--workers`. The runner currently constructs an address on its fixed private
subnet and uses the configured SSH account. Use a compatible ARM64 Cortex-A53
Armbian Trixie worker with established noninteractive SSH from the controller,
Python 3,
coreutils, tar, a CPU thermal sensor at zone 0 and a matching network
interface name. Verify with `--stage-only` first. The tarball is cached under
`$CPU_WORKER_HOME/.cache/hpl-<digest>` (defaults to the controller home, set CPU_WORKER_PREFIX for a different IPv4 /24) on each selected board. The first worker
coordinates MPI. The controller uses SSH to launch the proxies, so worker-to-worker
SSH and inbound MPI ports on the controller are unnecessary.

## Cooling and interpretation

Use one MPI rank per board and one BLAS thread. The runner refuses a CPU
above 65 C at admission. Each guard samples temperature every 250 ms and
terminates its process at 80 C or after 12 seconds. A short test can finish
between sensor updates. Give boards time to cool before repeating. Avoid
sustained or all-core tests until cooling is upgraded.

Every invocation that reaches launch saves a UTC-stamped directory under
`~/linpack/results` with `result.json` and the raw `hpl.log` for any test.
Check the exit code and the passed field. HPL checks the scaled residual
against 16. HPCG is a serial 16x16x16 QuickPath check. STREAM runs three
iterations on three arrays of 524288 doubles. OSU exchanges 8-byte messages
for latency and 64 KiB messages for bandwidth. CoreMark checks known seed,
list, matrix and state CRCs at 1000 iterations. Its short-duration error
is expected and the run cannot supply a valid score. 7-Zip compresses and
extracts a 256 KiB fixture and compares the bytes. These checks establish
functionality only. Keep application throughput and model inference separate.

## Rebuild offline on the controller

The ready ARM64 package and checksum are `~/linpack/hpl-arm64.tgz` and
`~/linpack/hpl-arm64.sha256`. The original Netlib HPL 2.3 archive, matching
source tree and Debian ARM64 packages are in `~/linpack` and `~/linpack/debs`.
Other upstream archives and 7-Zip are under `~/cpu-bench/sources`. Keep those
directories with this repository. Run `bash rebuild.sh` from this directory
when idle. It verifies the source and package hashes before extracting and
uses GCC, G++, make, MPICH 4.2.1 and OpenBLAS 0.3.29. Rebuilding creates a
new package digest. Staging verifies the package and checks the worker files.
The scripts alone do not include the third-party archives.

## Sources

- [Netlib HPL 2.3](https://www.netlib.org/benchmark/hpl/hpl-2.3.tar.gz)
- [HPCG reference](https://github.com/hpcg-benchmark/hpcg/tree/114602d458d1034faa52b71e4c15aba9b3a17698)
- [STREAM](https://www.cs.virginia.edu/stream/FTP/Code/stream.c)
- [OSU Micro-Benchmarks 7.5-1](https://mvapich.cse.ohio-state.edu/download/mvapich/osu-micro-benchmarks-7.5-1.tar.gz)
- [CoreMark](https://github.com/eembc/coremark/tree/96a71e474305e2ba177bcc5427a46f5429582bc8)
- [Debian 7-Zip](https://packages.debian.org/trixie/7zip)
