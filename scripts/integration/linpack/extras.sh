#!/bin/bash
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
cd "$HOME/cpu-bench/sources"
sha256sum -c "$src/sources.sha256"
for f in *.tar.gz; do tar xzf "$f"; done
mkdir -p ../bin
dpkg-deb -x 7zip_*deb ../seven
cp ../seven/usr/lib/7zip/7za ../bin/
gcc -O3 -DSTREAM_ARRAY_SIZE=524288 -DNTIMES=3 stream.c -o ../bin/stream
(cd coremark-*; gcc -O2 -I. -Iposix -DITERATIONS=1000 -DFLAGS_STR='"-O2"' core_{list_join,main,matrix,state,util}.c posix/core_portme.c -o ../../bin/coremark)
(cd hpcg-*; make -j2 arch=Linux_Serial; cp bin/xhpcg ../../bin/)
lib=$HOME/linpack/pkg/usr/lib/aarch64-linux-gnu
export LD_LIBRARY_PATH=$lib
cd osu-micro-*
CC=gcc CXX=g++ CPPFLAGS="-I$lib/mpich/include" LIBS="-L$lib -lmpich" ./configure --disable-mpi4
make -j2 -C c/mpi/pt2pt/standard osu_latency osu_bw
cp c/mpi/pt2pt/standard/{osu_latency,osu_bw} ~/cpu-bench/bin/
