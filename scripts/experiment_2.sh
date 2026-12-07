#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd)"
NS3_ROOT="$(cd -- "$PROJECT_ROOT/.." && pwd)"

EXPERIMENT_DIR="$PROJECT_ROOT/experiments/experiment_2"

DB_DIR="$EXPERIMENT_DIR/results/databases"
LOG_DIR="$EXPERIMENT_DIR/results/logs"

LANES=3
VEHICLES_PER_LANE=5
SEEDS=(1 2 3 4 5 6 7 8 9 10)

EXAMPLE="nr-v2x-west-to-east-highway"

# Common args
COMMON_ARGS=(
    "--numLanes=${LANES}"
    "--numVehiclesPerLane=${VEHICLES_PER_LANE}"
    "--enableOneTxPerLane=false"
    "--interVehicleDist=20"
    "--interLaneDist=4"
    "--slMaxTxTransNumPssch=5"
    "--saveDb=true"
)

CONFIGURATIONS=(
    "random:false"
    "sensing:true"
)

cd "$NS3_ROOT"

for config in "${CONFIGURATIONS[@]}"; do

    IFS=':' read -r mode sensing <<< "$config"

    MODE_DB_DIR="$DB_DIR/$mode"
    MODE_LOG_DIR="$LOG_DIR/$mode"

    mkdir -p "$MODE_DB_DIR" "$MODE_LOG_DIR"

    echo "=========================================="
    echo "Configuration: $mode"
    echo "Enable sensing: $sensing"
    echo "=========================================="

    for seed in "${SEEDS[@]}"; do

        tag="${mode}_seed${seed}"
        log_file="$MODE_LOG_DIR/${tag}.log"

        echo "Running: $tag"
	
	# enableSensing - gets set to true/false to simulate random resource selection vs sensing-based resource selection.
        args=(
            "--simTag=${tag}"
            "--outputDir=${MODE_DB_DIR}/"
            "--RngRun=${seed}"
            "--enableSensing=${sensing}"
            "${COMMON_ARGS[@]}"
        )

        printf -v args_string '%s ' "${args[@]}"

        if ./ns3 run "$EXAMPLE ${args_string}" > "$log_file" 2>&1; then
            echo "Completed: $tag"
        else
            echo "FAILED: $tag"
            echo "Check log: $log_file"
            exit 1
        fi

    done
done

echo "=========================================="
echo "All Experiment 2 simulations completed."
echo "Databases: $DB_DIR"
echo "Logs:      $LOG_DIR"
echo "=========================================="
