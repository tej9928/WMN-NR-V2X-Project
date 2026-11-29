#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd)"
NS3_ROOT="$(cd -- "$PROJECT_ROOT/.." && pwd)"

EXPERIMENT_DIR="$PROJECT_ROOT/experiments/experiment_2_a"
DB_DIR="$EXPERIMENT_DIR/results/databases"
LOG_DIR="$EXPERIMENT_DIR/results/logs"

# Keep the number of vehicles and lanes fixed. Only inter-vehicle
# distance changes, so this experiment isolates spatial density.
LANES=3
VEHICLES_PER_LANE=5
INTER_VEHICLE_DISTANCES=(40 30 20 15 10)
INTER_LANE_DIST=4
SEEDS=(1 2 3 4 5 6 7 8 9 10)

EXAMPLE="nr-v2x-west-to-east-highway"

# Keep these settings identical to Experiment 2.
COMMON_ARGS=(
    "--numLanes=${LANES}"
    "--numVehiclesPerLane=${VEHICLES_PER_LANE}"
    "--enableOneTxPerLane=false"
    "--interLaneDist=${INTER_LANE_DIST}"
    "--slMaxTxTransNumPssch=5"
    "--saveDb=true"
)

CONFIGURATIONS=(
    "random:false"
    "sensing:true"
)

cd "$NS3_ROOT"

TOTAL_RUNS=$((${#INTER_VEHICLE_DISTANCES[@]} * ${#SEEDS[@]} * ${#CONFIGURATIONS[@]}))

echo "============================================================"
echo "Experiment 2_a: Sensing vs Random across spatial densities"
echo "============================================================"
echo "Topology:       ${LANES} lanes x ${VEHICLES_PER_LANE} vehicles"
echo "Total UEs:      $((LANES * VEHICLES_PER_LANE)) (fixed)"
echo "Inter-vehicle:  ${INTER_VEHICLE_DISTANCES[*]} metres"
echo "Seeds:          ${SEEDS[*]}"
echo "Configurations: random, sensing"
echo "Total runs:     ${TOTAL_RUNS}"
echo "============================================================"

for distance in "${INTER_VEHICLE_DISTANCES[@]}"; do
    for config in "${CONFIGURATIONS[@]}"; do
        IFS=':' read -r mode sensing <<< "$config"

        MODE_DB_DIR="$DB_DIR/$mode"
        MODE_LOG_DIR="$LOG_DIR/$mode"
        mkdir -p "$MODE_DB_DIR" "$MODE_LOG_DIR"

        echo
        echo "------------------------------------------------------------"
        echo "Inter-vehicle distance: ${distance} m"
        echo "Configuration:          ${mode}"
        echo "Enable sensing:          ${sensing}"
        echo "------------------------------------------------------------"

        for seed in "${SEEDS[@]}"; do
            tag="${mode}_ivd_${distance}m_seed${seed}"
            db_file="${MODE_DB_DIR}/${tag}-${EXAMPLE}.db"
            log_file="${MODE_LOG_DIR}/${tag}.log"

            if [[ -s "$db_file" ]]; then
                echo "[SKIP] Existing database: $db_file"
                continue
            fi

            echo "[RUN] $tag"

            args=(
                "--simTag=${tag}"
                "--outputDir=${MODE_DB_DIR}/"
                "--RngRun=${seed}"
                "--enableSensing=${sensing}"
                "--interVehicleDist=${distance}"
                "${COMMON_ARGS[@]}"
            )

            printf -v args_string '%s ' "${args[@]}"

            if ./ns3 run "$EXAMPLE ${args_string}" > "$log_file" 2>&1; then
                if [[ ! -s "$db_file" ]]; then
                    echo "[ERROR] Run completed but expected database is missing:"
                    echo "        $db_file"
                    echo "        Check log: $log_file"
                    exit 1
                fi
                echo "[OK] $tag"
            else
                echo "[FAILED] $tag"
                echo "Check log: $log_file"
                exit 1
            fi
        done
    done
done

echo
echo "============================================================"
echo "Experiment 2_a simulations processed."
echo "Databases: $DB_DIR"
echo "Logs:      $LOG_DIR"
echo "============================================================"

