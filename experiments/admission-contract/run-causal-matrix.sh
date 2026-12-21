#!/usr/bin/env bash
set -euo pipefail
if [[ $# != 3 ]]; then
  echo 'Usage: run-causal-matrix.sh ENVTEST_ASSETS FLUX_ASSETS OUTPUT_ROOT' >&2
  exit 2
fi
experiment_directory=$(cd -- "$(dirname -- "$0")" && pwd)
mkdir -p -- "$3"
for repeat in 1 2 3; do
  for treatment in fault-only default tuned; do
    python3 "$experiment_directory/run.py" \
      --assets "$1" --flux-assets "$2" \
      --treatment "$treatment" --fault-mode etcd-pause --pause-seconds 35 \
      --output "$3/$repeat-$treatment"
  done
done
