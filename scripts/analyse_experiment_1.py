
#!/usr/bin/env python3

import csv
import sqlite3
import statistics
from pathlib import Path

import matplotlib.pyplot as plt


# --------------------------------------------------
# Directory configuration
# --------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent

EXPERIMENT_DIR = PROJECT_ROOT / "experiments" / "experiment_1"

DB_DIR = EXPERIMENT_DIR / "results" / "databases"
PLOT_DIR = EXPERIMENT_DIR / "results" / "plots"
ANALYSIS_DIR = EXPERIMENT_DIR / "analysis"

DATABASE_SUFFIX = "-nr-v2x-west-to-east-highway.db"


# --------------------------------------------------
# Experiment configuration
# --------------------------------------------------

LANES = 3
VEHICLES_PER_LANE = [5, 9, 13, 17]

ROAD_LENGTH = 320.0

SEEDS = list(range(1, 11))


# --------------------------------------------------
# Database processing
# --------------------------------------------------

def analyse_database(db_path):
    """
    Read transmitter-level PRR values from one simulation
    database and return the average PRR and neighbour count.

    PRR values in avrgPrr are stored as fractions (0 to 1).
    They are converted to percentages here.
    """

    connection = sqlite3.connect(db_path)

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT avrgPrr, numNieb
            FROM avrgPrr
        """)

        rows = cursor.fetchall()

    finally:
        connection.close()

    if not rows:
        raise ValueError("No PRR records found in avrgPrr")

    transmitter_prrs = [
        float(row[0]) * 100.0
        for row in rows
        if row[0] is not None
    ]

    neighbour_counts = [
        float(row[1])
        for row in rows
        if row[1] is not None
    ]

    if not transmitter_prrs:
        raise ValueError("No valid PRR values found")

    run_mean_prr = statistics.mean(transmitter_prrs)

    run_mean_neighbours = (
        statistics.mean(neighbour_counts)
        if neighbour_counts
        else 0.0
    )

    return run_mean_prr, run_mean_neighbours


# --------------------------------------------------
# Main analysis
# --------------------------------------------------

def main():

    ANALYSIS_DIR.mkdir(parents=True, exist_ok=True)
    PLOT_DIR.mkdir(parents=True, exist_ok=True)

    summary = []

    print("=" * 75)
    print("Experiment 1: Impact of Vehicle Density")
    print("=" * 75)

    for vehicles in VEHICLES_PER_LANE:

        total_vehicles = LANES * vehicles

        # Calculate the spacing required to maintain
        # the fixed longitudinal road length.
        inter_vehicle_distance = ROAD_LENGTH / (vehicles - 1)

        density = 1000.0 / inter_vehicle_distance

        run_means = []
        run_neighbours = []

        print()
        print("-" * 75)
        print(f"Vehicles per lane       : {vehicles}")
        print(f"Total vehicles          : {total_vehicles}")
        print(f"Inter-vehicle distance  : {inter_vehicle_distance:.4f} m")
        print(f"Vehicle density         : {density:.2f} vehicles/km/lane")
        print("-" * 75)

        for seed in SEEDS:

            tag = f"density_v{vehicles}_seed{seed}"

            db_path = DB_DIR / f"{tag}{DATABASE_SUFFIX}"

            if not db_path.exists():
                print(f"WARNING: Database not found: {db_path.name}")
                continue

            try:
                mean_prr, mean_neighbours = analyse_database(db_path)

                run_means.append(mean_prr)
                run_neighbours.append(mean_neighbours)

                print(
                    f"Seed {seed:2d} | "
                    f"PRR: {mean_prr:7.3f}% | "
                    f"Average neighbours: {mean_neighbours:.2f}"
                )

            except (sqlite3.Error, ValueError) as error:
                print(f"WARNING: Could not analyse {db_path.name}: {error}")

        if not run_means:
            print(f"WARNING: No successful runs for {vehicles} vehicles/lane")
            continue

        mean_prr = statistics.mean(run_means)

        # Sample standard deviation requires at least two runs.
        std_prr = (
            statistics.stdev(run_means)
            if len(run_means) > 1
            else 0.0
        )

        mean_neighbours = (
            statistics.mean(run_neighbours)
            if run_neighbours
            else 0.0
        )

        result = {
            "vehicles_per_lane": vehicles,
            "total_vehicles": total_vehicles,
            "road_length_m": ROAD_LENGTH,
            "inter_vehicle_distance_m": inter_vehicle_distance,
            "density_vehicles_per_km_per_lane": density,
            "successful_runs": len(run_means),
            "mean_prr_percent": mean_prr,
            "std_prr_percent": std_prr,
            "mean_neighbours": mean_neighbours,
        }

        summary.append(result)

        print()
        print(
            f"Summary | "
            f"PRR: {mean_prr:.3f}% "
            f"(SD: {std_prr:.3f}) | "
            f"Successful runs: {len(run_means)}"
        )

    # --------------------------------------------------
    # Save CSV summary
    # --------------------------------------------------

    if not summary:
        raise RuntimeError(
            "No experiment results could be analysed. "
            "Check the database directory and filenames."
        )

    csv_path = ANALYSIS_DIR / "density_prr_summary.csv"

    fieldnames = [
        "vehicles_per_lane",
        "total_vehicles",
        "road_length_m",
        "inter_vehicle_distance_m",
        "density_vehicles_per_km_per_lane",
        "successful_runs",
        "mean_prr_percent",
        "std_prr_percent",
        "mean_neighbours",
    ]

    with csv_path.open("w", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(summary)

    print()
    print(f"CSV summary saved to: {csv_path}")

    # --------------------------------------------------
    # Generate PRR vs vehicle density plot
    # --------------------------------------------------

    x = [
        row["density_vehicles_per_km_per_lane"]
        for row in summary
    ]

    y = [
        row["mean_prr_percent"]
        for row in summary
    ]

    errors = [
        row["std_prr_percent"]
        for row in summary
    ]

    plt.figure(figsize=(8, 5))

    plt.errorbar(
        x,
        y,
        yerr=errors,
        marker="o",
        capsize=5,
        linewidth=2,
    )

    plt.xlabel("Vehicle Density (vehicles/km/lane)")
    plt.ylabel("Average Packet Reception Ratio (%)")
    plt.title("Vehicle Density vs Packet Reception Ratio")

    plt.xticks(x)
    plt.ylim(0, 105)

    plt.grid(True, linestyle="--", alpha=0.5)
    plt.tight_layout()

    plot_path = PLOT_DIR / "density_vs_prr.png"

    plt.savefig(plot_path, dpi=300)
    plt.close()

    print(f"Plot saved to: {plot_path}")

    # --------------------------------------------------
    # Final summary
    # --------------------------------------------------

    print()
    print("=" * 75)
    print("EXPERIMENT 1 SUMMARY")
    print("=" * 75)

    for row in summary:
        print(
            f"{row['density_vehicles_per_km_per_lane']:6.2f} vehicles/km/lane | "
            f"{row['total_vehicles']:2d} UEs | "
            f"PRR: {row['mean_prr_percent']:.3f}% "
            f"(SD: {row['std_prr_percent']:.3f}) | "
            f"Runs: {row['successful_runs']}"
        )

    print("=" * 75)


if __name__ == "__main__":
    main()

