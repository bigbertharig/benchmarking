#!/bin/bash
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$HOME/linpack"
cd "$HOME/linpack"
if ! test -f hpl-2.3.tar.gz; then
  curl --fail --location https://www.netlib.org/benchmark/hpl/hpl-2.3.tar.gz -o hpl-2.3.tar.gz
fi
echo '32c5c17d22330e6f2337b681aded51637fb6008d3f0eb7c277b163fadd612830  hpl-2.3.tar.gz' | sha256sum -c -
sha256sum -c "$src/packages.sha256"
mkdir -p pkg
for f in debs/*.deb; do dpkg-deb -x "$f" pkg; done
bash "$src/extras.sh"
tar xzf hpl-2.3.tar.gz
lib=$PWD/pkg/usr/lib/aarch64-linux-gnu
export LD_LIBRARY_PATH=$lib:$lib/openblas-pthread
cd hpl-2.3
sed -e "s|^ARCH .*|ARCH = swarm|" -e "s|^TOPdir .*|TOPdir = $PWD|" -e "s|^MPinc .*|MPinc = -I$lib/mpich/include|" -e "s|^MPlib .*|MPlib = $lib/libmpich.so.12|" -e "s|^LAlib .*|LAlib = $lib/openblas-pthread/libopenblas.so.0 -lm|" -e 's|^LINKER .*|LINKER = gcc|' -e '/^CCFLAGS /s/$/ -mcpu=cortex-a53/' setup/Make.Linux_PII_CBLAS > Make.swarm
make -j3 arch=swarm > ../make.log 2>&1 || { tail -14 ../make.log;exit 1; }
cd ..
mkdir -p run/lib
cp hpl-2.3/bin/swarm/xhpl pkg/usr/bin/mpiexec.hydra run/
cp pkg/usr/bin/hydra_pmi_proxy run/proxy
for f in run/{xhpl,proxy,mpiexec.hydra}; do ldd "$f" |awk '/=> .*linpack/{print $3}' |while read path;do cp -L "$path" run/lib/;done;done
LD_LIBRARY_PATH=$PWD/run/lib ldd run/xhpl
du -sh run
cp "$HOME"/cpu-bench/bin/{xhpcg,stream,coremark,7za,osu_latency,osu_bw} run/
cp "$src/guard.py" "$src/hydra_pmi_proxy" run/
chmod +x run/hydra_pmi_proxy
(cd run; sha256sum xhpcg stream coremark 7za osu_latency osu_bw xhpl proxy hydra_pmi_proxy mpiexec.hydra guard.py lib/* > SHA256SUMS)
tar czf hpl-arm64.tgz -C run .
sha256sum hpl-arm64.tgz > hpl-arm64.sha256
