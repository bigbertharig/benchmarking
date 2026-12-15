#!/bin/bash
set -eu
base=$HOME/benchmarking/results/local/campaigns/cooperative-cpu
B=$base/gg14-build
g++ -O3 -Wall -std=c++17 -march=armv8-a -I$HOME/llama.cpp/ggml/include stage.cpp -L$B/ggml/src -Wl,--start-group -lggml -lggml-cpu -lggml-base -Wl,--end-group -pthread -ldl -lm -o "$base/stage-qwen"

g++ -std=c++17 -O2 -Wall -Wextra -I"$HOME/llama.cpp/include" -I"$HOME/llama.cpp/ggml/include" tokenizer.cpp -L"$HOME/llama.cpp/build/bin" -Wl,-rpath,"$HOME/llama.cpp/build/bin" -lllama -o "$base/tok14"
