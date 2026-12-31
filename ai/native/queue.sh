#!/usr/bin/env bash
# Wait for a shared machine to be free, train one run to its end, confirm the result, then stop.
#
#   ai/native/queue.sh RUN INIT BASELINE [train.py options]
#
# Training starts once every GPU has been empty and enough memory available for IDLE_MIN minutes
# in a row. If it is interrupted it queues again and resumes from last.pt. The best checkpoint is
# then measured on new walls against the rule agents and against BASELINE.
set -uo pipefail
cd "$(dirname "$0")/../.."
run=$1 init=$2 baseline=$3
shift 3
out=runs/native/$run
gpus=${GPUS:-4} idle_min=${IDLE_MIN:-10} min_free_gb=${MIN_FREE_GB:-150} poll=${POLL:-60}
max_failures=${MAX_FAILURES:-5}
mkdir -p "$out"
exec 9>"$out/queue.lock"
flock -n 9 || { echo "$run is already queued"; exit 1; }

say() { echo "$(date '+%F %T') $*" | tee -a "$out/queue.log"; }

idle() {
    local used free
    used=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits) || return 1
    [ "$(wc -l <<<"$used")" -ge "$gpus" ] || return 1
    awk '$1 > 1000 { busy = 1 } END { exit busy }' <<<"$used" || return 1
    free=$(awk '/^MemAvailable/ { print int($2 / 1e6) }' /proc/meminfo)
    [ "$free" -ge "$min_free_gb" ]
}

wait_idle() {
    local n=0
    say "waiting for $gpus empty GPUs and ${min_free_gb} GB of memory"
    while [ "$n" -lt "$idle_min" ]; do
        if idle; then n=$((n + 1)); else n=0; fi
        sleep "$poll"
    done
}

failures=0
while true; do
    wait_idle
    resume=()
    [ -f "$out/last.pt" ] && resume=(--resume)
    say "training starts ${resume[*]}"
    OMP_NUM_THREADS=36 nice -n 10 .venv/bin/torchrun --nproc-per-node "$gpus" \
        -m ai.native.train --run "$run" --init "$init" "$@" "${resume[@]}" 9>&- \
        2>&1 | tee -a "$out/console.log" && break
    failures=$((failures + 1))
    say "training stopped early ($failures/$max_failures)"
    [ "$failures" -ge "$max_failures" ] && { say "giving up"; exit 1; }
done

say "training finished; confirming on new walls"
seed=${CONFIRM_SEED:-1200000000}
nice -n 10 .venv/bin/python -m ai.native.evaluate "$out/best.pt" --seed "$seed" \
    --walls "${CONFIRM_WALLS:-100000}" --out "$out/confirm-lv5.json" 9>&- &&
nice -n 10 .venv/bin/python -m ai.native.evaluate "$out/best.pt" --seed "$seed" \
    --walls "${CONFIRM_WALLS:-100000}" --versus "$baseline" \
    --out "$out/confirm-versus.json" 9>&- || { say "confirmation failed"; exit 1; }
say "done"
