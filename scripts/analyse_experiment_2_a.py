
#!/usr/bin/env python3
"""
Analyse Experiment 2a: Random vs sensing-based resource
selection across different vehicle densities.

The longitudinal road length is fixed at 320 m per lane.
The number of vehicles per lane is varied, and the
inter-vehicle distance is adjusted accordingly.

Vehicle density is calculated using the inverse of the
inter-vehicle distance:

    density = 1000 / inter_vehicle_distance

For every database:
    - Read transmitter-level PRR from avrgPrr.
    - Convert avrgPrr from [0, 1] to percent.
    - Calculate mean PRR across transmitting vehicles.
    - Retain mean numNieb as a diagnostic.

Across runs:
    - Calculate mean and sample standard deviation.
    - Compare sensing and random for the same density and seed.
    - Calculate sensing-minus-random PRR difference per seed.

Plot error bars show +/- one sample standard deviation.
They are not confidence intervals.
"""

from pathlib import Path
import csv
import sqlite3
import statistics
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


# --------------------------------------------------
# Directory configuration
# --------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent

EXPERIMENT_DIR = PROJECT_ROOT / "experiments" / "experiment_2_a"

DATABASE_DIR = EXPERIMENT_DIR / "results" / "databases"
ANALYSIS_DIR = EXPERIMENT_DIR / "analysis"
PLOT_DIR = EXPERIMENT_DIR / "results" / "plots"


# --------------------------------------------------
# Experiment configuration
# --------------------------------------------------

NUM_LANES = 3
VEHICLES_PER_LANE = [5, 9, 13, 17]

ROAD_LENGTH_M = 320.0
INTER_LANE_DISTANCE_M = 4.0

SEEDS = list(range(1, 11))

CONFIGURATIONS = ["random", "sensing"]

EXAMPLE_SUFFIX = "-nr-v2x-west-to-east-highway.db"


# --------------------------------------------------
# Helper functions
# --------------------------------------------------

def mean_or_none(values):
    return statistics.mean(values) if values else None


def stdev_or_zero(values):
    if len(values) >= 2:
        return statistics.stdev(values)
    return 0.0 if values else None


def inter_vehicle_distance(vehicles_per_lane):
    return ROAD_LENGTH_M / (vehicles_per_lane - 1)


def density_vehicles_per_km_per_lane(vehicles_per_lane):
    """
    Calculate spacing-based linear density.

    Density is the reciprocal of the inter-vehicle distance:
        density = 1000 / IVD

    This produces the original Experiment 1 values:
        5 vehicles/lane  -> 12.5 vehicles/km/lane
        9 vehicles/lane  -> 25.0 vehicles/km/lane
        13 vehicles/lane -> 37.5 vehicles/km/lane
        17 vehicles/lane -> 50.0 vehicles/km/lane
    """
    distance = inter_vehicle_distance(vehicles_per_lane)
    return 1000.0 / distance


def database_path(configuration, vehicles_per_lane, seed):
    filename = (
        f"{configuration}_density_v{vehicles_per_lane}_seed{seed}"
        f"{EXAMPLE_SUFFIX}"
    )

    return DATABASE_DIR / configuration / filename


def analyse_database(path, expected_transmitters):

    if not path.is_file():
        raise FileNotFoundError(f"Missing database: {path}")

    connection = sqlite3.connect(str(path))

    try:
        rows = connection.execute(
            "SELECT avrgPrr, numNieb FROM avrgPrr"
        ).fetchall()

    finally:
        connection.close()

    prrs = [
        float(row[0]) * 100.0
        for row in rows
        if row[0] is not None
    ]

    neighbours = [
        float(row[1])
        for row in rows
        if row[1] is not None
    ]

    if not prrs:
        raise RuntimeError(f"No valid avrgPrr records in {path}")

    if len(prrs) != expected_transmitters:
        raise RuntimeError(
            f"{path}: expected {expected_transmitters} transmitter PRR rows, "
            f"found {len(prrs)}. Check the simulation topology and TX settings."
        )

    return {
        "transmitters": len(prrs),
        "mean_prr_percent": statistics.mean(prrs),
        "mean_neighbours": mean_or_none(neighbours),
    }


def write_csv(path, rows, fieldnames):

    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


# --------------------------------------------------
# Plotting
# --------------------------------------------------

def create_prr_plot(summary_rows):

    fig, ax = plt.subplots(figsize=(9, 5.5))

    styles = {
        "random": {"marker": "o", "linestyle": "--"},
        "sensing": {"marker": "s", "linestyle": "-"},
    }

    ordered_vehicles = sorted(VEHICLES_PER_LANE)

    x_values = [
        density_vehicles_per_km_per_lane(v)
        for v in ordered_vehicles
    ]

    for configuration in CONFIGURATIONS:

        by_vehicles = {
            row["vehicles_per_lane"]: row
            for row in summary_rows
            if row["configuration"] == configuration
        }

        means = [
            by_vehicles[v]["mean_prr_percent"]
            for v in ordered_vehicles
        ]

        errors = [
            by_vehicles[v]["std_prr_percent"]
            for v in ordered_vehicles
        ]

        ax.errorbar(
            x_values,
            means,
            yerr=errors,
            label=configuration.capitalize(),
            marker=styles[configuration]["marker"],
            linestyle=styles[configuration]["linestyle"],
            linewidth=2,
            markersize=7,
            capsize=4,
        )

    ax.set_xlabel("Vehicle Density (vehicles/km/lane)")
    ax.set_ylabel("Average PRR (%)")
    ax.set_title(
        "Sensing-Based vs Random Resource Selection Across Vehicle Densities"
    )

    ax.set_xticks(x_values)
    ax.set_xticklabels([f"{x:.1f}" for x in x_values])

    ax.set_ylim(0, 105)
    ax.grid(axis="y", linestyle="--", alpha=0.6)
    ax.legend(title="Resource selection")

    fig.tight_layout()

    fig.savefig(
        PLOT_DIR / "sensing_vs_random_across_densities.png",
        dpi=300
    )

    plt.close(fig)


def create_gain_plot(gain_rows):

    ordered_vehicles = sorted(VEHICLES_PER_LANE)

    x_values = [
        density_vehicles_per_km_per_lane(v)
        for v in ordered_vehicles
    ]

    by_vehicles = {
        row["vehicles_per_lane"]: row
        for row in gain_rows
    }

    means = [
        by_vehicles[v]["mean_gain_percent_points"]
        for v in ordered_vehicles
    ]

    errors = [
        by_vehicles[v]["std_gain_percent_points"]
        for v in ordered_vehicles
    ]

    fig, ax = plt.subplots(figsize=(9, 5.5))

    ax.errorbar(
        x_values,
        means,
        yerr=errors,
        marker="o",
        linewidth=2,
        markersize=7,
        capsize=4,
    )

    ax.axhline(0, color="black", linewidth=1, linestyle="--")

    ax.set_xlabel("Vehicle Density (vehicles/km/lane)")
    ax.set_ylabel("Sensing PRR - Random PRR (percentage points)")
    ax.set_title("PRR Gain from Sensing-Based Resource Selection")

    ax.set_xticks(x_values)
    ax.set_xticklabels([f"{x:.1f}" for x in x_values])

    ax.grid(axis="y", linestyle="--", alpha=0.6)

    fig.tight_layout()

    fig.savefig(
        PLOT_DIR / "sensing_prr_gain_across_densities.png",
        dpi=300
    )

    plt.close(fig)


# --------------------------------------------------
# Main analysis
# --------------------------------------------------

def main():

    ANALYSIS_DIR.mkdir(parents=True, exist_ok=True)
    PLOT_DIR.mkdir(parents=True, exist_ok=True)

    per_run_rows = []
    metrics_by_condition_seed = {}

    print("=" * 90)
    print("Experiment 2a: Sensing vs Random Across Vehicle Densities")
    print("=" * 90)

    # --------------------------------------------------
    # Process individual simulation databases
    # --------------------------------------------------

    for vehicles in VEHICLES_PER_LANE:

        distance = inter_vehicle_distance(vehicles)
        density = density_vehicles_per_km_per_lane(vehicles)

        expected_transmitters = NUM_LANES * vehicles

        print()
        print("-" * 90)
        print(f"Vehicles per lane:      {vehicles}")
        print(f"Total UEs:               {expected_transmitters}")
        print(f"Inter-vehicle distance:  {distance:.4f} m")
        print(f"Vehicle density:         {density:.3f} vehicles/km/lane")
        print("-" * 90)

        for configuration in CONFIGURATIONS:

            for seed in SEEDS:

                path = database_path(configuration, vehicles, seed)

                metrics = analyse_database(
                    path,
                    expected_transmitters
                )

                row = {
                    "configuration": configuration,
                    "vehicles_per_lane": vehicles,
                    "total_vehicles": expected_transmitters,
                    "road_length_m": ROAD_LENGTH_M,
                    "inter_vehicle_distance_m": distance,
                    "density_vehicles_per_km_per_lane": density,
                    "seed": seed,
                    **metrics,
                }

                per_run_rows.append(row)

                metrics_by_condition_seed[
                    (configuration, vehicles, seed)
                ] = metrics

                print(
                    f"{configuration:7s} | "
                    f"Seed {seed:2d} | "
                    f"PRR {metrics['mean_prr_percent']:7.3f}% | "
                    f"Neighbours {metrics['mean_neighbours']:.2f}"
                )

    # --------------------------------------------------
    # Save per-run CSV
    # --------------------------------------------------

    write_csv(
        ANALYSIS_DIR / "experiment_2_a_per_run.csv",
        per_run_rows,
        [
            "configuration",
            "vehicles_per_lane",
            "total_vehicles",
            "road_length_m",
            "inter_vehicle_distance_m",
            "density_vehicles_per_km_per_lane",
            "seed",
            "transmitters",
            "mean_prr_percent",
            "mean_neighbours",
        ],
    )

    # --------------------------------------------------
    # Calculate summary statistics and sensing gain
    # --------------------------------------------------

    summary_rows = []
    gain_rows = []

    for vehicles in VEHICLES_PER_LANE:

        distance = inter_vehicle_distance(vehicles)
        density = density_vehicles_per_km_per_lane(vehicles)

        condition_stats = {}

        for configuration in CONFIGURATIONS:

            values = [
                metrics_by_condition_seed[
                    (configuration, vehicles, seed)
                ]["mean_prr_percent"]
                for seed in SEEDS
            ]

            neighbour_values = [
                metrics_by_condition_seed[
                    (configuration, vehicles, seed)
                ]["mean_neighbours"]
                for seed in SEEDS
                if metrics_by_condition_seed[
                    (configuration, vehicles, seed)
                ]["mean_neighbours"] is not None
            ]

            stats = {
                "successful_runs": len(values),
                "mean_prr_percent": statistics.mean(values),
                "std_prr_percent": stdev_or_zero(values),
                "mean_neighbours": mean_or_none(neighbour_values),
            }

            condition_stats[configuration] = stats

            summary_rows.append({
                "configuration": configuration,
                "vehicles_per_lane": vehicles,
                "total_vehicles": NUM_LANES * vehicles,
                "road_length_m": ROAD_LENGTH_M,
                "inter_vehicle_distance_m": distance,
                "density_vehicles_per_km_per_lane": density,
                **stats,
            })

        # Compare sensing and random using the same seed numbers.
        paired_gains = [
            metrics_by_condition_seed[
                ("sensing", vehicles, seed)
            ]["mean_prr_percent"]
            -
            metrics_by_condition_seed[
                ("random", vehicles, seed)
            ]["mean_prr_percent"]
            for seed in SEEDS
        ]

        gain_rows.append({
            "vehicles_per_lane": vehicles,
            "total_vehicles": NUM_LANES * vehicles,
            "road_length_m": ROAD_LENGTH_M,
            "inter_vehicle_distance_m": distance,
            "density_vehicles_per_km_per_lane": density,
            "successful_seed_pairs": len(paired_gains),
            "mean_gain_percent_points": statistics.mean(paired_gains),
            "std_gain_percent_points": stdev_or_zero(paired_gains),
        })

    # --------------------------------------------------
    # Save summary CSVs
    # --------------------------------------------------

    write_csv(
        ANALYSIS_DIR / "experiment_2_a_summary.csv",
        summary_rows,
        [
            "configuration",
            "vehicles_per_lane",
            "total_vehicles",
            "road_length_m",
            "inter_vehicle_distance_m",
            "density_vehicles_per_km_per_lane",
            "successful_runs",
            "mean_prr_percent",
            "std_prr_percent",
            "mean_neighbours",
        ],
    )

    write_csv(
        ANALYSIS_DIR / "experiment_2_a_sensing_gain.csv",
        gain_rows,
        [
            "vehicles_per_lane",
            "total_vehicles",
            "road_length_m",
            "inter_vehicle_distance_m",
            "density_vehicles_per_km_per_lane",
            "successful_seed_pairs",
            "mean_gain_percent_points",
            "std_gain_percent_points",
        ],
    )

    # --------------------------------------------------
    # Generate plots
    # --------------------------------------------------

    create_prr_plot(summary_rows)
    create_gain_plot(gain_rows)

    # --------------------------------------------------
    # Print final summary
    # --------------------------------------------------

    print()
    print("=" * 110)
    print("EXPERIMENT 2a SUMMARY")
    print("=" * 110)

    print(
        f"{'Vehicles/lane':>13} "
        f"{'Density':>12} "
        f"{'Random PRR':>20} "
        f"{'Sensing PRR':>20} "
        f"{'Sensing gain':>18}"
    )

    print("-" * 110)

    gain_by_vehicles = {
        row["vehicles_per_lane"]: row
        for row in gain_rows
    }

    for vehicles in VEHICLES_PER_LANE:

        random_stats = next(
            row for row in summary_rows
            if row["vehicles_per_lane"] == vehicles
            and row["configuration"] == "random"
        )

        sensing_stats = next(
            row for row in summary_rows
            if row["vehicles_per_lane"] == vehicles
            and row["configuration"] == "sensing"
        )

        gain = gain_by_vehicles[vehicles]

        density = density_vehicles_per_km_per_lane(vehicles)

        print(
            f"{vehicles:13d} "
            f"{density:12.3f} "
            f"{random_stats['mean_prr_percent']:8.3f}% "
            f"(SD {random_stats['std_prr_percent']:.3f}) "
            f"{sensing_stats['mean_prr_percent']:8.3f}% "
            f"(SD {sensing_stats['std_prr_percent']:.3f}) "
            f"{gain['mean_gain_percent_points']:+8.3f} pp"
        )

    print("=" * 110)

    print("\nGenerated files:")

    print(ANALYSIS_DIR / "experiment_2_a_per_run.csv")
    print(ANALYSIS_DIR / "experiment_2_a_summary.csv")
    print(ANALYSIS_DIR / "experiment_2_a_sensing_gain.csv")

    print(PLOT_DIR / "sensing_vs_random_across_densities.png")
    print(PLOT_DIR / "sensing_prr_gain_across_densities.png")


if __name__ == "__main__":

    try:
        main()

    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)

