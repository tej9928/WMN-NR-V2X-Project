
#!/usr/bin/env bash

set -euo pipefail

# --------------------------------------------------
# Directory configuration
# --------------------------------------------------

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd)"
NS3_ROOT="$(cd -- "$PROJECT_ROOT/.." && pwd)"

EXPERIMENT_DIR="$PROJECT_ROOT/experiments/experiment_1"

DB_DIR="$EXPERIMENT_DIR/results/databases"
LOG_DIR="$EXPERIMENT_DIR/results/logs"

# --------------------------------------------------
# Experiment configuration
# --------------------------------------------------

EXAMPLE="nr-v2x-west-to-east-highway"

LANES=3
VEHICLES_PER_LANE=(5 9 13 17)

# Fixed longitudinal distance between first and last
# vehicle in each lane.
ROAD_LENGTH=320.0

SEEDS=(1 2 3 4 5 6 7 8 9 10)

# --------------------------------------------------
# Common simulation arguments
# --------------------------------------------------

COMMON_ARGS=(
    "--numLanes=${LANES}"
    "--enableOneTxPerLane=false"
    "--interLaneDist=4"
    "--enableSensing=false"
    "--slMaxTxTransNumPssch=5"
    "--saveDb=true"
)

# --------------------------------------------------
# Prepare directories
# --------------------------------------------------

mkdir -p "$DB_DIR" "$LOG_DIR"

cd "$NS3_ROOT"

if [[ ! -x "./ns3" ]]; then
    echo "ERROR: ns-3 executable not found at $NS3_ROOT/./ns3"
    exit 1
fi

# --------------------------------------------------
# Run experiment
# --------------------------------------------------

TOTAL_RUNS=$((${#VEHICLES_PER_LANE[@]} * ${#SEEDS[@]}))
CURRENT_RUN=0

echo "=================================================="
echo "Experiment 1: Impact of Vehicle Density"
echo "=================================================="
echo "Fixed road length: ${ROAD_LENGTH} m"
echo "Number of lanes: $LANES"
echo "Vehicles per lane: ${VEHICLES_PER_LANE[*]}"
echo "Seeds: ${SEEDS[*]}"
echo "Total simulation runs: $TOTAL_RUNS"
echo "=================================================="

for vehicles in "${VEHICLES_PER_LANE[@]}"; do

    # Calculate spacing so that:
    # (vehicles - 1) * interVehicleDist = ROAD_LENGTH
    distance=$(awk -v road_length="$ROAD_LENGTH" -v n="$vehicles" \
    'BEGIN { printf "%.12f", road_length / (n - 1) }')

    density=$(awk -v d="$distance" \
        'BEGIN { printf "%.2f", 1000 / d }')

    total_ues=$((LANES * vehicles))

    echo
    echo "--------------------------------------------------"
    echo "Vehicles per lane: $vehicles"
    echo "Total UEs: $total_ues"
    echo "Inter-vehicle distance: ${distance} m"
    echo "Vehicle density: ${density} vehicles/km/lane"
    echo "--------------------------------------------------"

    for seed in "${SEEDS[@]}"; do

        CURRENT_RUN=$((CURRENT_RUN + 1))

        tag="density_v${vehicles}_seed${seed}"
        log_file="$LOG_DIR/${tag}.log"

        echo
        echo "[$CURRENT_RUN/$TOTAL_RUNS] Running: $tag"

        args=(
            "--numVehiclesPerLane=${vehicles}"
            "--interVehicleDist=${distance}"
            "--simTag=${tag}"
            "--outputDir=${DB_DIR}/"
            "--RngRun=${seed}"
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

echo
echo "=================================================="
echo "Experiment 1 completed successfully."
echo "Total runs: $CURRENT_RUN"
echo "Databases: $DB_DIR"
echo "Logs: $LOG_DIR"
echo "=================================================="

