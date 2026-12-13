#!/bin/bash
set -eu
base=/data/bench-staging/llama-independent-chat-b12977
docker run --rm --network none --user "$(id -u):$(id -g)" -v "$PWD:/work" -w /work -v "$base-src:/src:ro" -v "$base-mixed-build:/build:ro" --entrypoint g++ llama-mixed-build:20261202 -std=c++17 -O2 -I/src/include -I/src/ggml/include -I/src/vendor "$1.cpp" -o "$1" -L/build/bin -Wl,-rpath,/build/bin -Wl,-rpath-link,/usr/local/cuda/lib64/stubs -L/usr/local/cuda/lib64/stubs -lllama -lggml -lggml-base -lggml-cpu -lggml-cuda -lggml-vulkan -lcuda
sha256sum "$1" "$1.cpp" > "$1.sha256"

