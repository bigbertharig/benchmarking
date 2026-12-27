#!/usr/bin/env bash
# Work through a queue of models on several lanes under one thermal guard. A lane is one card or a
# group of cards joined with + (one model split across them); the harness checks each model fits its
# lane and picks the context and split (worker_lane.sh). Each lane takes the next model as soon as it
# finishes the last one. Phase 6 pauses the lane for review. A load failure fails the batch.
# usage: run_worker_lanes.sh <lane-list> <model-id> [model-id ...]
# Examples: run_worker_lanes.sh 1,2,3,4 qwen2.5-coder:7b ministral-3:8b gemma-4:e4b minicpm5:2b
#           run_worker_lanes.sh 1+3,4+5 mellum2.1:12b-a2.5b ornith-1.5:9b
# Start it as a run, so it is in the rig's report (a reboot shows it as interrupted and the manager offers
# to resume it; MANAGER.md, "Runs"):
#   rigctl run-start --run lanes-NAME [--env LANE_START_AT=7] -- /bin/bash $0 4+5 gemma-4:12b
# Or detached by hand, as the riguser user: lanes reach the rig manager through riguser's ssh alias for the Pi,
# which root does not have (as root every lane is refused). For example:
#   sudo systemd-run --unit=bench-lanes-NAME -p User=riguser -p WorkingDirectory=/home/riguser \
#        [--setenv=LANE_START_AT=7 --setenv=LANE_RUN_SUFFIX=_r2] /bin/bash $0 4+5 gemma-4:12b
# Queue order is pick-up order: put the slowest models first. A SIGTERM (thermal guard or operator)
# stops every lane and its container.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TREE="$(cd "$HERE/../../../../.." && pwd)"
if ((BASH_VERSINFO[0] < 5 || (BASH_VERSINFO[0] == 5 && BASH_VERSINFO[1] < 1))); then
  echo "Lane supervision requires Bash 5.1 or later" >&2
  exit 2
fi
if (( $# < 2 )) || [[ ! $1 =~ ^[0-9]+([+,][0-9]+)*$ ]]; then
  echo "Expected lanes and at least one model ID" >&2
  exit 2
fi
GPUS=$1; shift
declare -A cards=() models=()
for gpu in ${GPUS//[+,]/ }; do
  if [[ -v cards[$gpu] || $gpu =~ ^0[0-9] ]]; then echo "Duplicate or invalid GPU" >&2; exit 2; fi
  cards[$gpu]=1
done
for model in "$@"; do
  [[ $model =~ ^[A-Za-z0-9][A-Za-z0-9_./:+-]*$ ]] || exit 2
  slug=$(printf '%s' "$model" | tr ':.' '__' | tr -cd 'A-Za-z0-9_-')
  if [[ -v models[$slug] ]]; then echo "Duplicate model output name" >&2; exit 2; fi
  models[$slug]=1
done
guard="$TREE/scripts/startup_thermal_monitor.py"
[[ -r $guard ]] || { echo "Thermal monitor unavailable" >&2; exit 1; }
LOGDIR="/mnt/shared/logs/benchmarks/worker_lanes_$(date +%Y%m%d_%H%M%S)_$$"
mkdir "$LOGDIR" || exit 1
QUEUE="$LOGDIR/queue.txt"
printf '%s\n' "$@" > "$QUEUE" || exit 1
requested=$#
IFS=',' read -r -a gpus <<< "$GPUS"
declare -A running=()
monitor=""
finish() {
  local rc=$? result=failed review=false
  trap - EXIT
  trap '' TERM INT
  for p in "${!running[@]}"; do
    pkill -TERM -P "$p" 2>/dev/null
    kill -TERM "$p" 2>/dev/null
  done
  for p in "${!running[@]}"; do wait "$p" 2>/dev/null; done
  if [[ -n $monitor ]]; then
    kill "$monitor" 2>/dev/null || rc=1
    wait "$monitor" 2>/dev/null
  fi
  local remaining
  remaining=$(wc -l < "$QUEUE") || { remaining=$requested; rc=1; }
  if (( rc == 0 )); then
    result=passed
    if (( remaining > 0 )) || compgen -G "$LOGDIR/*_readiness.json" >/dev/null; then
      review=true
      result=review
    fi
  fi
  printf '{"run_id":"%s","status":"%s","requested":%d,"remaining":%d,"review":%s}\n' \
    "${LOGDIR##*/}" "$result" "$requested" "$remaining" "$review" > "$LOGDIR/terminal.tmp" &&
    mv "$LOGDIR/terminal.tmp" "$LOGDIR/terminal.json" || rc=1
  if [[ $review == true && $rc == 0 ]]; then rc=2; fi
  echo "$(date +%T) ALL_LANES_DONE status=$rc remaining=$remaining terminal=$LOGDIR/terminal.json"
  exit "$rc"
}
trap finish EXIT
trap 'exit 143' TERM INT
python3 -u "$guard" --output "$LOGDIR/thermal.csv" --duration 86400 \
  --interval 2 --abort-cpu-c 95 --abort-pid $$ --fast-gpu-ms 500 > "$LOGDIR/monitor.log" 2>&1 &
monitor=$!
echo "queue: $# models -> $QUEUE; logs: $LOGDIR; monitor pid $monitor"
sleep 1
for gpu in "${gpus[@]}"; do
  kill -0 "$monitor" 2>/dev/null || exit 1
  "$HERE/worker_lane.sh" "$gpu" "$QUEUE" > "$LOGDIR/lane_gpu${gpu//+/-}.log" 2>&1 &
  running[$!]=$gpu
  echo "$(date +%T) lane gpu$gpu pid $!"
  if [[ $gpu != "${gpus[-1]}" ]]; then sleep 5; fi
done
status=0
while (( ${#running[@]} )); do
  finished=""
  wait -n -p finished "$monitor" "${!running[@]}" || status=1
  if [[ -z ${finished:-} || $finished == "$monitor" ]]; then
    echo "Thermal supervision lost" >&2
    exit 1
  fi
  unset 'running[$finished]'
done
exit "$status"
