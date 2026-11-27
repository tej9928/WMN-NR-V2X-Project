#!/bin/bash

set -euo pipefail

NS3_ROOT="$HOME/ns3-v2x"
PROJECT_DIR="$NS3_ROOT/WMN-NR-V2X-Project/experiments/experiment_3"

NO_RETX_DB="$PROJECT_DIR/results/databases/no_retx"
BLIND_RETX_DB="$PROJECT_DIR/results/databases/blind_retx"

NO_RETX_LOG="$PROJECT_DIR/results/logs/no_retx"
BLIND_RETX_LOG="$PROJECT_DIR/results/logs/blind_retx"

SEEDS=(1 2 3 4 5 6 7 8 9 10)

mkdir -p "$NO_RETX_DB" "$BLIND_RETX_DB"
mkdir -p "$NO_RETX_LOG" "$BLIND_RETX_LOG"

run_experiment() {
    local config="$1"
    local max_tx="$2"
    local seed="$3"

    local output_dir log_dir tag

    if [[ "$config" == "no_retx" ]]; then
        output_dir="$NO_RETX_DB"
        log_dir="$NO_RETX_LOG"
    else
        output_dir="$BLIND_RETX_DB"
        log_dir="$BLIND_RETX_LOG"
    fi

    tag="exp3_${config}_seed${seed}"

    local db_file="$output_dir/${tag}-nr-v2x-west-to-east-highway.db"
    local log_file="$log_dir/${tag}.log"

    if [[ -e "$db_file" ]]; then
        echo "ERROR: Database already exists: $db_file"
        echo "Refusing to overwrite existing results."
        exit 1
    fi

    echo "Running $config | maxTx=$max_tx | seed=$seed"
    
    # All the cmd line parameters are identical to the previous experiments, we only vary the slMaxTxTransNumPssch here
    local command="nr-v2x-west-to-east-highway \
        --numLanes=3 \
        --numVehiclesPerLane=5 \
        --enableOneTxPerLane=false \
        --interVehicleDist=20 \
        --interLaneDist=4 \
        --enableSensing=false \
        --slMaxTxTransNumPssch=$max_tx \
        --saveDb=true \
        --RngRun=$seed \
        --simTag=$tag \
        --outputDir=$output_dir/"

    if "$NS3_ROOT/ns3" run "$command" > "$log_file" 2>&1; then
        if [[ -s "$db_file" ]]; then
            echo "SUCCESS: $db_file"
        else
            echo "ERROR: Database missing. Check $log_file"
            exit 1
        fi
    else
        echo "ERROR: Simulation failed. Check $log_file"
        tail -40 "$log_file"
        exit 1
    fi
}

cd "$NS3_ROOT"

echo "Experiment 3: Blind retransmissions vs no retransmissions"
echo "No retransmissions: maxTx=1"
echo "Blind retransmissions: maxTx=5"
echo "Seeds: 1-10"
echo

# We limit slMaxTxTransNumPssch to 1 to simulate no retransmissions and 5 to simulate blind retransmissions
# We run each case for 10 seeds and then average out the results
for seed in "${SEEDS[@]}"; do
    run_experiment "no_retx" 1 "$seed"
    run_experiment "blind_retx" 5 "$seed"
done

echo
echo "Experiment 3 (retransmissions) completed successfully."
