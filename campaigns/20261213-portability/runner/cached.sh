#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export LC_ALL=C
for n in 6 7; do
  test "$(cat /sys/class/drm/card$n/device/vendor)" = 0x1002
done
args=(--rm --network none --user "$(id -u):$(id -g)" --group-add "$(stat -c %g /dev/dri/renderD134)" --device /dev/dri/renderD134 --device /dev/dri/renderD135 --gpus all --ulimit core=0
 -v "/data/bench-staging/bb-night-20261213:/work:ro" -v "$PWD:/trial:ro" -w /work -v /data/bench-staging/llama-independent-chat-b12977-mixed-build:/build:ro
 -v /data/model-hotset:/hot:ro -v /data/bench-staging/bb-night-20261213/cache/qwen3-1.7b:/tiny:ro -v /data/bench-staging/bb-night-20261213/cache/llama-3.2-3b:/ll:ro -v /data/bench-staging/bb-night-20261213/cache/qwen2.5-coder-14b:/coder:ro
 -e VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/radeon_icd.json -e XDG_CACHE_HOME=/tmp -e CUDA_DEVICE_ORDER=PCI_BUS_ID -e PYTHONDONTWRITEBYTECODE=1)
image=llama-mixed-build:20261202

