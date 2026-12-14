#!/usr/bin/env bash
# NEW_MODEL_INTEGRATION Phase 6 smoke on the runtime at :PORT: pipeline (fixed set, small), code smoke
# (the first 50 HumanEval problems; the full HumanEval + MBPP run is Phase 9, with the chosen settings),
# reasoning limit 10. usage: phase4.sh <model-id> <run-tag> [port] [extra reasoning flags...]
set -uo pipefail
model=$1; tag=$2; port=${3:-11434}; shift 3 2>/dev/null || shift $#
repo=$(cd "$(dirname "$0")/../.." && pwd)
logs="${BENCHMARK_OUTPUT_DIR:-$repo/results/phase4}"
locks="${BENCHMARK_LOCK_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/benchmarking/locks}"
mkdir -p "$logs" "$locks"
L="$logs/phase4_${tag}"
alive() {  # on a dead runtime, say why (exit code, OOM, rig guard action, earlyoom) before giving up
  curl -sf "http://127.0.0.1:$port/v1/models" >/dev/null && return 0
  echo "RUNTIME DOWN before $1"
  echo "Inspect the configured runtime owner for load, OOM or guard diagnostics."
  exit 3
}
common=(--rm --network host -e BENCHMARK_DISABLE_AUTO_RESERVE=1
        -v "$locks:/host-lock" -e BENCH_EVAL_LOCK=/host-lock/bench-evalplus.lock)  # one EvalPlus scoring at a time
if [[ -n "${BENCHMARK_SHARED_DATA:-}" ]]; then common+=(-v "$BENCHMARK_SHARED_DATA:/mnt/shared:ro"); fi
# Installed suite images can write their score ledger and locks under the rig
# results path. Grant only that subdirectory when the operator supplies it.
if [[ -n "${BENCHMARK_LEDGER_DIR:-}" ]]; then
  [[ -d "$BENCHMARK_LEDGER_DIR" ]] || { echo "missing ledger directory" >&2; exit 2; }
  common+=(-v "$BENCHMARK_LEDGER_DIR:/mnt/shared/plans/shoulders/benchmarking/results:rw")
fi
alive pipeline
docker run "${common[@]}" -v "$logs/bench-pipeline/history:/results" \
  -v "$repo:/benchmark-scripts:ro" \
  bench-pipeline --model "$model" --runtime-base "http://localhost:$port" --run-name "${tag}" --run-class smoke \
  > "${L}_pipeline.log" 2>&1; echo "pipeline exit=$?"
alive code
docker run "${common[@]}" -v "$logs/bench-code/history:/results" \
  bench-code --model "$model" --runtime-base "http://localhost:$port" --run-name "${tag}" --run-class smoke --tasks humaneval --limit 50 \
  > "${L}_code.log" 2>&1; echo "code exit=$?"
alive reasoning
docker run "${common[@]}" -v "$logs/bench-reasoning/history:/results" \
  -v "$repo:/benchmark-scripts:ro" \
  bench-reasoning --model "$model" --runtime-base "http://localhost:$port" --run-name "${tag}" --run-class smoke \
  --limit 10 --log-samples "$@" > "${L}_reasoning.log" 2>&1; echo "reasoning exit=$?"
echo PHASE4_DONE
