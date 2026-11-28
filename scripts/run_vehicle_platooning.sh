#!/usr/bin/env bash
# Experiment 4: 3GPP TS 22.186 R.5.2-004 vehicle platooning.
# 5-vehicle platoon, leader -> 4 followers, 400 B at 30 msg/s, 130 km/h.
#
# Sweeps the sidelink resource reservation period (RRI) because the default
# 100 ms does not suit 33 ms traffic (see analysis). 0 = dynamic scheduling.
#
# Requires the C++ options --enableLeaderTx and --reservationPeriod in
# nr-v2x-west-to-east-highway.cc.
# Any parameter can be overridden from the environment, e.g.
#   RUNS=3 RRI_LIST="0 20" APP_DURATION_S=5 ./run_vehicle_platooning.sh

set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="${PROJECT_DIR:-$(cd -- "$SCRIPT_DIR/.." && pwd)}"
NS3_ROOT="${NS3_ROOT:-$(cd -- "$PROJECT_DIR/.." && pwd)}"
EXPERIMENT_DIR="${EXPERIMENT_DIR:-$PROJECT_DIR/experiments/experiment_4_vehicle_platooning}"

SIM_NAME="${SIM_NAME:-nr-v2x-west-to-east-highway}"
RUNS="${RUNS:-10}"
FIRST_RNG_RUN="${FIRST_RNG_RUN:-1}"
APP_DURATION_S="${APP_DURATION_S:-20}"
MAX_PSSCH_TX="${MAX_PSSCH_TX:-5}"          # same as experiment_1; set 1 to disable blind retransmissions
STOP_ON_FAIL="${STOP_ON_FAIL:-0}"          # 1 = abort the sweep on the first failed run
RRI_LIST="${RRI_LIST:-0 20 40 100}"        # ms; 0 = dynamic. Periodic values must be multiples of the 20-slot sidelink pool (20, 40, 60, 80, 100)
T2_SLOTS="${T2_SLOTS:-20}"                 # selection window end; keeps the PDB under 25 ms (1 ms slots)

# R.5.2-004 scenario
NUM_LANES="${NUM_LANES:-1}"
VEHICLES_PER_LANE="${VEHICLES_PER_LANE:-5}"
INTER_VEHICLE_DIST_M="${INTER_VEHICLE_DIST_M:-20}"
INTER_LANE_DIST_M="${INTER_LANE_DIST_M:-4}"
SPEED_KMH="${SPEED_KMH:-130}"
PAYLOAD_BYTES="${PAYLOAD_BYTES:-400}"
MSG_RATE="${MSG_RATE:-30}"

SPEED_MPS="$(awk -v k="$SPEED_KMH" 'BEGIN { printf "%.5f", k / 3.6 }')"
DATA_RATE_KBPS="$(awk -v b="$PAYLOAD_BYTES" -v r="$MSG_RATE" 'BEGIN { printf "%.3f", b * 8 * r / 1000 }')"

DB_DIR="$EXPERIMENT_DIR/results/databases"
LOG_DIR="$EXPERIMENT_DIR/results/logs"
mkdir -p "$DB_DIR" "$LOG_DIR" "$EXPERIMENT_DIR/analysis"
FAIL_FILE="$EXPERIMENT_DIR/results/failed_runs.txt"
: > "$FAIL_FILE"

if [[ ! -x "$NS3_ROOT/ns3" ]]; then
    echo "ERROR: ns-3 launcher not found or not executable: $NS3_ROOT/ns3" >&2
    exit 1
fi

cd "$NS3_ROOT"

echo "============================================================"
echo "Experiment 4: Vehicle Platooning (3GPP R.5.2-004)"
echo "Platoon: $((NUM_LANES * VEHICLES_PER_LANE)) vehicles ($NUM_LANES lane(s)), gap ${INTER_VEHICLE_DIST_M} m"
echo "Speed: ${SPEED_KMH} km/h (${SPEED_MPS} m/s)"
echo "Traffic: ${PAYLOAD_BYTES} B at ${MSG_RATE} msg/s (${DATA_RATE_KBPS} kb/s), ${APP_DURATION_S} s"
echo "Max PSSCH transmissions: $MAX_PSSCH_TX | T2: $T2_SLOTS slots"
echo "Reservation periods (ms): $RRI_LIST"
echo "Runs per setting: $RUNS | First RngRun: $FIRST_RNG_RUN"
echo "============================================================"

for rri in $RRI_LIST; do
for ((i=0; i<RUNS; i++)); do
    rng_run=$((FIRST_RNG_RUN + i))
    tag="vehicle_platooning_tx${MAX_PSSCH_TX}_rri${rri}_run${rng_run}"
    db_file="$DB_DIR/${tag}-${SIM_NAME}.db"
    log_file="$LOG_DIR/${tag}.log"

    # Existing results for this exact configuration are overwritten.
    rm -f "$db_file"

    args=(
        "--enableLeaderTx=true"
        "--enableOneTxPerLane=false"
        "--numLanes=$NUM_LANES"
        "--numVehiclesPerLane=$VEHICLES_PER_LANE"
        "--interVehicleDist=$INTER_VEHICLE_DIST_M"
        "--interLaneDist=$INTER_LANE_DIST_M"
        "--speed=$SPEED_MPS"
        "--packetSizeBe=$PAYLOAD_BYTES"
        "--dataRateBe=$DATA_RATE_KBPS"
        "--simTime=$APP_DURATION_S"
        "--enableSensing=false"
        "--reservationPeriod=$rri"
        "--t2=$T2_SLOTS"
        "--slMaxTxTransNumPssch=$MAX_PSSCH_TX"
        "--saveDb=true"
        "--RngRun=$rng_run"
        "--simTag=$tag"
        "--outputDir=$DB_DIR/"
    )

    echo
    echo "[RRI=${rri} ms, $((i + 1))/$RUNS] Running RngRun=$rng_run"
    echo "Database: $db_file"
    echo "Log:      $log_file"

    failed=0
    if ! ./ns3 run "$SIM_NAME ${args[*]}" >"$log_file" 2>&1; then
        echo "FAILED (RRI=$rri, RngRun=$rng_run). Last lines of $log_file:" >&2
        tail -n 6 "$log_file" >&2 || true
        failed=1
    elif [[ ! -s "$db_file" ]]; then
        echo "FAILED (RRI=$rri, RngRun=$rng_run): database was not created" >&2
        failed=1
    fi

    if [[ $failed -eq 1 ]]; then
        rm -f "$db_file"   # a crashed run leaves a truncated database; keep it out of the analysis
        echo "RRI=$rri RngRun=$rng_run log=$log_file" >> "$FAIL_FILE"
        if [[ "$STOP_ON_FAIL" == "1" ]]; then
            exit 1
        fi
        continue
    fi

    echo "Completed RRI=$rri RngRun=$rng_run"
done
done

echo
echo "Sweep finished (RRI list: $RRI_LIST, $RUNS runs each)."
if [[ -s "$FAIL_FILE" ]]; then
    echo "WARNING: $(wc -l < "$FAIL_FILE") run(s) failed and were excluded:"
    cat "$FAIL_FILE"
fi
echo "Databases: $DB_DIR"
echo "Logs:      $LOG_DIR"
echo
echo "Next: python3 $SCRIPT_DIR/analyse_vehicle_platooning.py"
