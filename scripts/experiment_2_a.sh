
#!/usr/bin/env bash

set -euo pipefail

# --------------------------------------------------
# Directory configuration
# --------------------------------------------------

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd)"
NS3_ROOT="$(cd -- "$PROJECT_ROOT/.." && pwd)"

EXPERIMENT_DIR="$PROJECT_ROOT/experiments/experiment_2_a"
DB_DIR="$EXPERIMENT_DIR/results/databases"
LOG_DIR="$EXPERIMENT_DIR/results/logs"

# --------------------------------------------------
# Experiment configuration
# --------------------------------------------------

LANES=3
VEHICLES_PER_LANE=(5 9 13 17)

ROAD_LENGTH=320.0
INTER_LANE_DIST=4

SEEDS=(1 2 3 4 5 6 7 8 9 10)

EXAMPLE="nr-v2x-west-to-east-highway"

CONFIGURATIONS=(
    "random:false"
    "sensing:true"
)

# --------------------------------------------------
# Common simulation arguments
# --------------------------------------------------

COMMON_ARGS=(
    "--numLanes=${LANES}"
    "--enableOneTxPerLane=false"
    "--interLaneDist=${INTER_LANE_DIST}"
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

TOTAL_RUNS=$((
    ${#VEHICLES_PER_LANE[@]} *
    ${#SEEDS[@]} *
    ${#CONFIGURATIONS[@]}
))

CURRENT_RUN=0

echo "============================================================"
echo "Experiment 2a: Sensing vs Random Across Vehicle Densities"
echo "============================================================"
echo "Fixed road length: ${ROAD_LENGTH} m"
echo "Number of lanes:   ${LANES}"
echo "Vehicles per lane: ${VEHICLES_PER_LANE[*]}"
echo "Seeds:             ${SEEDS[*]}"
echo "Configurations:    random, sensing"
echo "Total runs:        ${TOTAL_RUNS}"
echo "============================================================"

# --------------------------------------------------
# Run simulations
# --------------------------------------------------

for vehicles in "${VEHICLES_PER_LANE[@]}"; do

    # Keep the first-to-last vehicle distance fixed.
    distance=$(awk -v road_length="$ROAD_LENGTH" -v n="$vehicles" \
        'BEGIN { printf "%.12f", road_length / (n - 1) }')

    # Conventional vehicle count per fixed road length.
    density=$(awk -v n="$vehicles" -v road_length="$ROAD_LENGTH" \
        'BEGIN { printf "%.3f", n * 1000 / road_length }')

    total_ues=$((LANES * vehicles))

    echo
    echo "============================================================"
    echo "Vehicles per lane:       $vehicles"
    echo "Total UEs:                $total_ues"
    echo "Inter-vehicle distance:   ${distance} m"
    echo "Density:                  ${density} vehicles/km/lane"
    echo "============================================================"

    for config in "${CONFIGURATIONS[@]}"; do

        IFS=':' read -r mode sensing <<< "$config"

        MODE_DB_DIR="$DB_DIR/$mode"
        MODE_LOG_DIR="$LOG_DIR/$mode"

        mkdir -p "$MODE_DB_DIR" "$MODE_LOG_DIR"

        echo
        echo "------------------------------------------------------------"
        echo "Resource selection: $mode"
        echo "Enable sensing:     $sensing"
        echo "------------------------------------------------------------"

        for seed in "${SEEDS[@]}"; do

            CURRENT_RUN=$((CURRENT_RUN + 1))

            tag="${mode}_density_v${vehicles}_seed${seed}"

            db_file="${MODE_DB_DIR}/${tag}-${EXAMPLE}.db"
            log_file="${MODE_LOG_DIR}/${tag}.log"

            if [[ -s "$db_file" ]]; then
                echo "[$CURRENT_RUN/$TOTAL_RUNS] [SKIP] Existing database: $tag"
                continue
            fi

            echo "[$CURRENT_RUN/$TOTAL_RUNS] [RUN] $tag"

            args=(
                "--numVehiclesPerLane=${vehicles}"
                "--interVehicleDist=${distance}"
                "--simTag=${tag}"
                "--outputDir=${MODE_DB_DIR}/"
                "--RngRun=${seed}"
                "--enableSensing=${sensing}"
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
echo "Experiment 2a simulations processed."
echo "Total configurations: ${#VEHICLES_PER_LANE[@]}"
echo "Total simulation runs: ${TOTAL_RUNS}"
echo "Databases: $DB_DIR"
echo "Logs:      $LOG_DIR"
echo "============================================================"

