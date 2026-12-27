#!/usr/bin/env bash
# One lane: a card group (one GPU like 1, or several like 1+3) that takes models from a shared queue
# file and runs Phases 3-6 for each, until the queue is empty. Several lanes share one queue, so each
# group picks up the next model as soon as it frees up.
# Loads go through the llm-gateway rig manager (`rigctl load-model` over ssh): it checks the
# model fits the group and picks the context and tensor split, the rig loads it and confirms every layer
# is on the GPUs. A model that does not fit the group is skipped (LOAD FAILED with the reason).
# The lane holds a rig claim on its cards for its whole run (`rigctl claim lane-<group>`), so they stay
# reserved between loads; a refused claim = the lane does not run (LANE_REFUSED). The claim has a TTL
# that the lane renews while it runs, so a killed lane frees its cards on its own (llm-gateway
# MANAGER.md, "Reservations"). A card still busy when a load starts (another holder finishing) is
# waited for, reserved by the claim, up to LANE_LOAD_WAIT_S (default 3600 s).
# LANE_STOP_AFTER=5 stops each model after Phase 5 (load, litmus, decode record): a quick check.
# LANE_RUN_SUFFIX (e.g. _r2) is appended to every run name, so a re-run after a settings fix starts fresh
# instead of resuming the old run's checkpoints.
# Phase 6 runs chat diagnostics and pauses with the model available for review.
# LANE_START_AT=7 compares chat settings. LANE_EXPERIMENT=structured selects JSON calibration.
# Legacy selector values 4.5 and 3 remain accepted for old automation.
# usage: worker_lane.sh <gpu-group> <queue-file>     e.g. worker_lane.sh 1+3 queue.txt
set -uo pipefail
GROUP=$1; QUEUE=$2
GPUS=${GROUP//+/,}                 # 1,3
TAG=${GROUP//+/-}                  # 1-3
FIRST=$(printf '%s\n' "${GROUP//+/ }" | tr ' ' '\n' | sort -n | head -1)
PORT=$((11434 + FIRST))            # the manager's port rule: 11434 + the lowest GPU
CLAIM="lane-$TAG"
CLAIM_TTL=900                      # renewed every 300 s while the lane runs
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export LANE_PHASE_SCHEME=whole
RX=/mnt/shared/plans/shoulders/benchmarking/results/runtime_experiments
L=/mnt/shared/logs/benchmarks
STAMP=$(date +%Y%m%d)
RUNTIME_IMAGE=$(python3 -c 'import json; print(json.load(open("/mnt/shared/plans/shoulders/benchmarking/model_registry.json"))["runtime_image"])') || exit 1
HOST="${HARNESS_HOST:-pi}"
RIGCTL="${HARNESS_RIGCTL:-~/llm-gateway/tools/rigctl.py}"
say() { echo "$(date +%T) [gpu$TAG] $*"; }
rigctl() {  # ssh re-splits the remote line, so every argument is quoted for the remote shell
  local q=() a
  for a in "$@"; do q+=("$(printf '%q' "$a")"); done
  ssh -o BatchMode=yes -o ConnectTimeout=10 "$HOST" python3 "$RIGCTL" "${q[@]}"
}

PROFILE=""
LOADED_ARGS=""
unload() {
  [ -n "$PROFILE" ] || return 0
  rigctl unload "$PROFILE" > /dev/null 2>&1 || { say "unload of $PROFILE failed"; return 1; }
  PROFILE=""
}
load() {  # extra-args-string -> sets PROFILE, CTX, LOAD_S; nonzero with the reason in LOAD_ERR
  if [ -n "$PROFILE" ] && [ "$LOADED_ARGS" = "$MODEL|$1" ]; then return 0; fi  # already loaded this way
  unload || exit 1
  local s out
  s=$(date +%s.%N)
  out=$(rigctl load-model "$MODEL" --gpus "$GPUS" --claim "$CLAIM" --use benchmark "--args=$1" \
        --wait "${LANE_LOAD_WAIT_S:-3600}" --json)
  LOAD_ERR=$(python3 -c 'import json,sys; d=json.loads(sys.stdin.read() or "{}"); print((d.get("error") or {}).get("message", ""))' <<< "$out" 2>/dev/null)
  if [ -n "$LOAD_ERR" ] || ! grep -q '"state": "ready"' <<< "$out"; then
    LOAD_ERR=${LOAD_ERR:-$out}; return 1
  fi
  eval "$(python3 -c 'import json,shlex,sys; d=json.load(sys.stdin)
print("PROFILE=%s CTX=%s SPLIT=%s" % (shlex.quote(d["profile"]), d["ctx"], shlex.quote(str(d.get("tensor_split") or "-"))))' <<< "$out")"
  LOAD_S=$(python3 -c "print(round($(date +%s.%N)-$s,1))")
  LOADED_ARGS="$MODEL|$1"
}
prompt_tail() {
  curl -s "http://127.0.0.1:$PORT/apply-template" -d '{"messages":[{"role":"user","content":"hi"}]}' |
    python3 -c 'import json,sys; print(repr(json.load(sys.stdin)["prompt"][-24:]))'
}
next_model() {  # pop the first line of the queue under a lock; empty output when done
  (
    flock 8 || exit 1
    head -n 1 "$QUEUE" || exit 1
    sed -i '1d' "$QUEUE" || exit 1
  ) 8>"$QUEUE.lock"
}

RUN_ID="$(basename "$(dirname "$QUEUE")")"
if ! out=$(rigctl claim "$CLAIM" --gpus "$GPUS" --note "benchmark lane $RUN_ID" --owner "$CLAIM" \
            --ttl "$CLAIM_TTL" --purpose "benchmark lane $RUN_ID" 2>&1); then
  say "LANE_REFUSED: the rig manager did not give cards $GPUS to this lane: $out"; exit 2
fi
say "claim $CLAIM on GPU $GPUS (ttl $CLAIM_TTL s, renewed while the lane runs)"
( while sleep 300; do
    if ! rigctl renew-claim "$CLAIM" --owner "$CLAIM" --ttl "$CLAIM_TTL" > /dev/null 2>&1; then
      say "Claim renewal failed. Stopping lane."
      kill -TERM "$$"
      break
    fi
  done ) &
RENEWER=$!
finish() {
  local rc=$?
  trap - EXIT
  kill "$RENEWER" 2>/dev/null
  unload || rc=1
  rigctl unclaim "$CLAIM" > /dev/null 2>&1 || { say "unclaim of $CLAIM failed"; rc=1; }
  exit "$rc"
}
trap finish EXIT
trap 'exit 143' TERM INT   # stop_all / operator: still run finish (model unloaded, claim released)

lane_status=0
case "${LANE_EXPERIMENT:-chat}" in
  chat|structured) ;;
  *) say "Choose LANE_EXPERIMENT=chat or structured"; exit 2 ;;
esac
while true; do
  MODEL=$(next_model) || exit 1
  [ -n "$MODEL" ] || break
  slug=$(echo "$MODEL" | tr ':.' '__' | tr -cd 'A-Za-z0-9_-')
  resolved=$(python3 "$HERE/resolve_model.py" "$MODEL") || { lane_status=1; continue; }
  eval "$resolved"
  if [ "${LANE_START_AT:-3}" = "7" ] || [ "${LANE_START_AT:-3}" = "4.5" ]; then
    experiment=${LANE_EXPERIMENT:-chat}
    if ! load ""; then say "LOAD FAILED $MODEL: $LOAD_ERR"; lane_status=1; continue; fi
    report="$(dirname "$QUEUE")/${slug}_${experiment}.json"
    probe=("$HERE/chat_readiness.py" --calibrate)
    if [ "$experiment" = structured ]; then probe=("$HERE/structured_answers.py"); fi
    say "Phase 7 $experiment settings report: $report"
    python3 "${probe[@]}" --port "$PORT" --model "$MODEL" --profile "$PROFILE" \
      --out "$report" --repeats "${LANE_REPEATS:-1}" || lane_status=1
    unload || exit 1
    continue
  fi
  say "== $MODEL: Phase 3 (registry args: ${EXTRA:-none})"
  if ! load ""; then say "LOAD FAILED $MODEL: $LOAD_ERR"; lane_status=1; continue; fi
  say "loaded $PROFILE in ${LOAD_S}s: ctx $CTX split $SPLIT; vram $(nvidia-smi --query-gpu=memory.used --format=csv,noheader -i "$GPUS" | tr '\n' ' '); prompt tail $(prompt_tail)"
  SMOKE_RUN="${slug}_chat_v1_${RUN_ID}${LANE_RUN_SUFFIX:-}"
  LITMUS="$L/phase3_${SMOKE_RUN}_litmus.txt"
  say "Phase 4 litmus"; python3 "$HERE/litmus.py" "$PORT" | tee "$LITMUS" | sed "s/^/    /" || exit 1
  say "Phase 5 runtime characterization"
  if ! python3 "$HERE/runtime_char.py" "$MODEL" "$PORT" "$GPUS" "$LOAD_S" \
    "harness load ($PROFILE), lane GPU $GPUS" "$RX/${slug}_runtime_characterization_${STAMP}.json" \
    image="$RUNTIME_IMAGE" ctx_size="$CTX" tensor_split="$SPLIT" extra_args="${EXTRA:-none}" 2>&1 \
    | tee "$L/phase5_${SMOKE_RUN}_runtime.txt" \
    | grep -E "generation_tokens_per_second|avg_power_w" | sed "s/^/    /"; then
    say "PHASE 5 FAILED: runtime characterization is missing; Gate 8 remains blocked"
    lane_status=1
  fi
  if [ "${LANE_STOP_AFTER:-}" = "5" ] || [ "${LANE_STOP_AFTER:-}" = "3" ]; then
    unload || exit 1
    say "== $MODEL done (LANE_STOP_AFTER=${LANE_STOP_AFTER})"
    continue
  fi
  report="$(dirname "$QUEUE")/${slug}_readiness.json"
  say "Phase 6 chat readiness: $report"
  python3 "$HERE/chat_readiness.py" --port "$PORT" --model "$MODEL" --profile "$PROFILE" \
    --out "$report" || exit 1
  say "Review the conversation samples. Use LANE_START_AT=7 for chat settings or add LANE_EXPERIMENT=structured for JSON."
  say "== $MODEL PAUSED after Phase 6: $PROFILE stays loaded on GPU $GPUS (port $PORT)"
  PROFILE=""
  break
done
say LANE_DONE
exit "$lane_status"
