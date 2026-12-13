#!/bin/bash
set -euo pipefail
dir=../raw/http
mkdir "$dir"
name=bbpaired-http
model=(/data/bench-staging/bb-night-20261213/cache/llama-3.2-3b/*.gguf)
test "${#model[@]}" -eq 1
date -u +%FT%TZ > "$dir/start"
cid=$(docker run -d --rm --network none --gpus device=0 --name "$name" --ulimit core=0 -e CUDA_DEVICE_ORDER=PCI_BUS_ID -v "${model[0]}:/model.gguf:ro" llama-runtime:b12977 llama-server -m /model.gguf --host 127.0.0.1 --port 8080 -ngl 99 -c 8192 -np 2 --slots --metrics)
python3 power.py "$name" "$dir" > "$dir/power.log" 2>&1 &
monitor=$!
cleanup(){
 rc=$?
 set +e
 docker logs "$cid" >"$dir/server.log" 2>&1
 docker stop -t 8 "$cid" >/dev/null
 wait "$monitor" || { touch "$dir/STOP"; rc=3; }
 date -u +%FT%TZ > "$dir/finish"
 echo "$rc" > "$dir/exit"
 exit "$rc"
}
trap cleanup EXIT
timeout -k 10 300 docker run --rm --network "container:$cid" --user "$(id -u):$(id -g)" -v "$PWD:/trial:ro" -v "$PWD/$dir:/results" --entrypoint python3 llama-mixed-build:20261202 -B /trial/clients.py >"$dir/log" 2>&1
