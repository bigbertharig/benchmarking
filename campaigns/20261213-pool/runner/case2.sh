#!/bin/bash
source cached.sh
dir="../raw/$1"
mkdir "$dir"
date -u +%FT%TZ > "$dir/start"
name="bbpaired-$1"
trap 'rc=$?; date -u +%FT%TZ > "$dir/finish"; echo "$rc" > "$dir/exit"; echo "finished $dir exit=$rc"' EXIT
python3 power.py "$name" "$dir" > "$dir/power.log" 2>&1 &
monitor=$!
set +e
timeout -k 30 2400 docker run "${args[@]}" --name "$name" -v "$PWD/$dir:/results" --entrypoint python3 "$image" /trial/matrix2.py /results "$2" > "$dir/log" 2>&1
rc=$?
if [[ $rc == 124 || $rc == 137 ]]; then docker stop -t 5 "$name"; touch "$dir/STOP"; fi
wait "$monitor"
mc=$?
if [[ $mc != 0 ]]; then touch "$dir/STOP"; exit 3; fi
exit "$rc"

