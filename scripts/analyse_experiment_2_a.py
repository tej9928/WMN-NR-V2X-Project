#!/usr/bin/env python3
"""
Analyse Experiment 2_a: sensing-based vs random resource selection
across different inter-vehicle distances.

For every database:
  - Read transmitter-level PRR from avrgPrr.
  - Convert avrgPrr from [0, 1] to percent.
  - Calculate the mean across transmitting vehicles for that run.
  - Retain the mean numNieb as a diagnostic.

Across runs:
  - Calculate the mean and sample standard deviation of run-level PRR.
  - Compare sensing and random for the same distance and seed.
  - Calculate sensing-minus-random PRR difference per seed.

The plot error bars show +/- one sample standard deviation across run means.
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


SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
EXPERIMENT_DIR = PROJECT_ROOT / "experiments" / "experiment_2_a"

DATABASE_DIR = EXPERIMENT_DIR / "results" / "databases"
ANALYSIS_DIR = EXPERIMENT_DIR / "analysis"
PLOT_DIR = EXPERIMENT_DIR / "results" / "plots"

DISTANCES_M = [40, 30, 20, 15, 10]
SEEDS = list(range(1, 11))
CONFIGURATIONS = ["random", "sensing"]
NUM_LANES = 3
VEHICLES_PER_LANE = 5

EXAMPLE_SUFFIX = "-nr-v2x-west-to-east-highway.db"


def mean_or_none(values):
    return statistics.mean(values) if values else None


def stdev_or_zero(values):
    if len(values) >= 2:
        return statistics.stdev(values)
    return 0.0 if values else None


def density_vehicles_per_km_per_lane(distance_m):
    return 1000.0 / distance_m


def database_path(configuration, distance_m, seed):
    filename = (
        f"{configuration}_ivd_{distance_m}m_seed{seed}{EXAMPLE_SUFFIX}"
    )
    return DATABASE_DIR / configuration / filename


def analyse_database(path):
    if not path.is_file():
        raise FileNotFoundError(f"Missing database: {path}")

    connection = sqlite3.connect(str(path))
    try:
        rows = connection.execute(
            "SELECT avrgPrr, numNieb FROM avrgPrr"
        ).fetchall()
    finally:
        connection.close()

    prrs = [float(row[0]) * 100.0 for row in rows if row[0] is not None]
    neighbours = [
        float(row[1]) for row in rows if row[1] is not None
    ]

    if not prrs:
        raise RuntimeError(f"No valid avrgPrr records in {path}")

    expected_transmitters = NUM_LANES * VEHICLES_PER_LANE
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


def create_prr_plot(summary_rows):
    fig, ax = plt.subplots(figsize=(9, 5.5))

    styles = {
        "random": {"marker": "o", "linestyle": "--"},
        "sensing": {"marker": "s", "linestyle": "-"},
    }

    # Order the x-axis from low to high spatial density.
    ordered_distances = sorted(DISTANCES_M, reverse=True)
    x_values = [density_vehicles_per_km_per_lane(d) for d in ordered_distances]

    for configuration in CONFIGURATIONS:
        by_distance = {
            row["inter_vehicle_distance_m"]: row
            for row in summary_rows
            if row["configuration"] == configuration
        }
        means = [
            by_distance[d]["mean_prr_percent"]
            for d in ordered_distances
        ]
        errors = [
            by_distance[d]["std_prr_percent"]
            for d in ordered_distances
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

    ax.set_xlabel("Spatial density (vehicles/km/lane)")
    ax.set_ylabel("Average PRR (%)")
    ax.set_title("Sensing-Based vs Random Resource Selection Across Densities")
    ax.set_xticks(x_values)
    ax.set_xticklabels([
        f"{density_vehicles_per_km_per_lane(d):.1f}".rstrip("0").rstrip(".")
        for d in ordered_distances
    ])
    ax.set_ylim(0, 105)
    ax.grid(axis="y", linestyle="--", alpha=0.6)
    ax.legend(title="Resource selection")
    fig.tight_layout()
    fig.savefig(PLOT_DIR / "sensing_vs_random_across_densities.png", dpi=300)
    plt.close(fig)


def create_gain_plot(gain_rows):
    ordered_distances = sorted(DISTANCES_M, reverse=True)
    x_values = [density_vehicles_per_km_per_lane(d) for d in ordered_distances]
    by_distance = {row["inter_vehicle_distance_m"]: row for row in gain_rows}

    means = [by_distance[d]["mean_gain_percent_points"] for d in ordered_distances]
    errors = [by_distance[d]["std_gain_percent_points"] for d in ordered_distances]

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
    ax.set_xlabel("Spatial density (vehicles/km/lane)")
    ax.set_ylabel("Sensing PRR − Random PRR (percentage points)")
    ax.set_title("PRR Gain from Sensing-Based Resource Selection")
    ax.set_xticks(x_values)
    ax.set_xticklabels([
        f"{density_vehicles_per_km_per_lane(d):.1f}".rstrip("0").rstrip(".")
        for d in ordered_distances
    ])
    ax.grid(axis="y", linestyle="--", alpha=0.6)
    fig.tight_layout()
    fig.savefig(PLOT_DIR / "sensing_prr_gain_across_densities.png", dpi=300)
    plt.close(fig)


def main():
    ANALYSIS_DIR.mkdir(parents=True, exist_ok=True)
    PLOT_DIR.mkdir(parents=True, exist_ok=True)

    per_run_rows = []
    metrics_by_condition_seed = {}

    for distance in DISTANCES_M:
        density = density_vehicles_per_km_per_lane(distance)

        for configuration in CONFIGURATIONS:
            for seed in SEEDS:
                path = database_path(configuration, distance, seed)
                metrics = analyse_database(path)

                row = {
                    "configuration": configuration,
                    "inter_vehicle_distance_m": distance,
                    "density_vehicles_per_km_per_lane": density,
                    "seed": seed,
                    **metrics,
                }
                per_run_rows.append(row)
                metrics_by_condition_seed[(configuration, distance, seed)] = metrics

                print(
                    f"{configuration:7s} | IVD {distance:2d} m | "
                    f"density {density:6.1f} veh/km/lane | seed {seed:2d} | "
                    f"PRR {metrics['mean_prr_percent']:7.3f}%"
                )

    per_run_fields = [
        "configuration",
        "inter_vehicle_distance_m",
        "density_vehicles_per_km_per_lane",
        "seed",
        "transmitters",
        "mean_prr_percent",
        "mean_neighbours",
    ]
    write_csv(
        ANALYSIS_DIR / "experiment_2_a_per_run.csv",
        per_run_rows,
        per_run_fields,
    )

    summary_rows = []
    gain_rows = []

    for distance in DISTANCES_M:
        density = density_vehicles_per_km_per_lane(distance)
        condition_stats = {}

        for configuration in CONFIGURATIONS:
            values = [
                metrics_by_condition_seed[(configuration, distance, seed)]
                ["mean_prr_percent"]
                for seed in SEEDS
            ]
            neighbour_values = [
                metrics_by_condition_seed[(configuration, distance, seed)]
                ["mean_neighbours"]
                for seed in SEEDS
                if metrics_by_condition_seed[(configuration, distance, seed)]
                ["mean_neighbours"] is not None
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
                "inter_vehicle_distance_m": distance,
                "density_vehicles_per_km_per_lane": density,
                **stats,
            })

        paired_gains = [
            metrics_by_condition_seed[("sensing", distance, seed)]
            ["mean_prr_percent"]
            - metrics_by_condition_seed[("random", distance, seed)]
            ["mean_prr_percent"]
            for seed in SEEDS
        ]

        gain_rows.append({
            "inter_vehicle_distance_m": distance,
            "density_vehicles_per_km_per_lane": density,
            "successful_seed_pairs": len(paired_gains),
            "mean_gain_percent_points": statistics.mean(paired_gains),
            "std_gain_percent_points": stdev_or_zero(paired_gains),
        })

    write_csv(
        ANALYSIS_DIR / "experiment_2_a_summary.csv",
        summary_rows,
        [
            "configuration",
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
            "inter_vehicle_distance_m",
            "density_vehicles_per_km_per_lane",
            "successful_seed_pairs",
            "mean_gain_percent_points",
            "std_gain_percent_points",
        ],
    )

    create_prr_plot(summary_rows)
    create_gain_plot(gain_rows)

    print("\nExperiment 2_a summary")
    print("=" * 100)
    print(
        f"{'IVD (m)':>8} {'Density':>12} {'Random PRR':>20} "
        f"{'Sensing PRR':>20} {'Sensing gain':>18}"
    )
    print("-" * 100)

    gain_by_distance = {row["inter_vehicle_distance_m"]: row for row in gain_rows}
    for distance in DISTANCES_M:
        random_stats = next(
            row for row in summary_rows
            if row["inter_vehicle_distance_m"] == distance
            and row["configuration"] == "random"
        )
        sensing_stats = next(
            row for row in summary_rows
            if row["inter_vehicle_distance_m"] == distance
            and row["configuration"] == "sensing"
        )
        gain = gain_by_distance[distance]
        density = density_vehicles_per_km_per_lane(distance)

        print(
            f"{distance:8d} {density:12.1f} "
            f"{random_stats['mean_prr_percent']:8.3f}% "
            f"(SD {random_stats['std_prr_percent']:.3f}) "
            f"{sensing_stats['mean_prr_percent']:8.3f}% "
            f"(SD {sensing_stats['std_prr_percent']:.3f}) "
            f"{gain['mean_gain_percent_points']:+8.3f} pp"
        )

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

