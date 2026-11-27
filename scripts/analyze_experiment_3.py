#!/usr/bin/env python3

import csv
import sqlite3
import statistics
from pathlib import Path

import matplotlib.pyplot as plt


# --------------------------------------------------
# Paths and experiment configuration
# --------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent / "experiments" / "experiment_3"

NO_RETX_DIR = PROJECT_DIR / "results" / "databases" / "no_retx"
BLIND_RETX_DIR = PROJECT_DIR / "results" / "databases" / "blind_retx"

ANALYSIS_DIR = PROJECT_DIR / "analysis"
PLOTS_DIR = PROJECT_DIR / "results" / "plots"

ANALYSIS_DIR.mkdir(parents=True, exist_ok=True)
PLOTS_DIR.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------
# Read transmitter-side PRR from a simulation DB
# --------------------------------------------------

def extract_prr(database_path):
    connection = sqlite3.connect(database_path)

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT DISTINCT SEED, RUN
            FROM avrgPrr
        """)
        run_info = cursor.fetchall()

        if len(run_info) != 1:
            raise ValueError(
                f"Expected one SEED/RUN combination in {database_path}, "
                f"found: {run_info}"
            )

        seed, run = run_info[0]
        run_id = int(run)

        cursor.execute("""
            SELECT avrgPrr
            FROM avrgPrr
            WHERE txRx = 'tx'
              AND SEED = ?
              AND RUN = ?
        """, (seed, run))

        values = [row[0] for row in cursor.fetchall()]

        if not values:
            raise ValueError(
                f"No transmitter PRR records found in {database_path}"
            )

        # avrgPrr stores ratios between 0 and 1.
        # Convert the average transmitter PRR to percentage.
        mean_prr = statistics.mean(values) * 100

        return run_id, mean_prr, len(values)

    finally:
        connection.close()


# --------------------------------------------------
# Load all databases for one configuration
# --------------------------------------------------

def load_configuration(database_dir, filename_prefix):
    results = {}

    database_files = sorted(
        database_path
        for database_path in database_dir.glob(
            f"{filename_prefix}_seed*-nr-v2x-west-to-east-highway.db"
        )
        if database_path.stem.split("_seed")[-1].split("-")[0].isdigit()
    )

    if not database_files:
        print(f"WARNING: No databases found in {database_dir}")
        return results

    for database_path in database_files:
        run_id, prr, transmitter_count = extract_prr(database_path)

        if run_id in results:
            raise ValueError(
                f"Duplicate run ID {run_id} found in {database_dir}"
            )

        results[run_id] = {
            "prr": prr,
            "transmitters": transmitter_count,
            "database": database_path.name,
        }

        print(
            f"{filename_prefix} | Run {run_id:2d} | "
            f"PRR = {prr:.4f}% | "
            f"Transmitters = {transmitter_count}"
        )

    return results


# --------------------------------------------------
# Load both configurations
# --------------------------------------------------

print("\nExperiment 3: Blind Retransmissions vs No Retransmissions")
print("=" * 65)

no_retx = load_configuration(NO_RETX_DIR, "exp3_no_retx")
blind_retx = load_configuration(BLIND_RETX_DIR, "exp3_blind_retx")

common_runs = sorted(set(no_retx) & set(blind_retx))

missing_no_retx_runs = sorted(set(blind_retx) - set(no_retx))
missing_blind_retx_runs = sorted(set(no_retx) - set(blind_retx))

if missing_no_retx_runs:
    print("\nRuns missing from no_retx:", missing_no_retx_runs)

if missing_blind_retx_runs:
    print("Runs missing from blind_retx:", missing_blind_retx_runs)

if not common_runs:
    raise SystemExit(
        "\nNo matched runs available. Run both configurations first."
    )


# --------------------------------------------------
# Per-run comparison
# --------------------------------------------------

per_seed_rows = []

for run_id in common_runs:
    no_value = no_retx[run_id]["prr"]
    blind_value = blind_retx[run_id]["prr"]

    per_seed_rows.append({
        "run_id": run_id,
        "no_retx_prr_percent": no_value,
        "blind_retx_prr_percent": blind_value,
        "improvement_percentage_points": blind_value - no_value,
    })

per_seed_csv = ANALYSIS_DIR / "experiment_3_per_seed.csv"

with per_seed_csv.open("w", newline="") as file:
    writer = csv.DictWriter(
        file,
        fieldnames=[
            "run_id",
            "no_retx_prr_percent",
            "blind_retx_prr_percent",
            "improvement_percentage_points",
        ],
    )
    writer.writeheader()
    writer.writerows(per_seed_rows)


# --------------------------------------------------
# Summary statistics
# --------------------------------------------------

no_values = [no_retx[s]["prr"] for s in common_runs]
blind_values = [blind_retx[s]["prr"] for s in common_runs]

improvements = [
    blind_retx[s]["prr"] - no_retx[s]["prr"]
    for s in common_runs
]


def calculate_summary(values):
    return {
        "mean": statistics.mean(values),
        "std": statistics.stdev(values) if len(values) > 1 else 0.0,
        "n": len(values),
    }


no_summary = calculate_summary(no_values)
blind_summary = calculate_summary(blind_values)
improvement_summary = calculate_summary(improvements)

summary_rows = [
    {
        "configuration": "No retransmissions",
        "max_transmissions": 1,
        "mean_prr_percent": no_summary["mean"],
        "std_prr_percent": no_summary["std"],
        "number_of_runs": no_summary["n"],
    },
    {
        "configuration": "Blind retransmissions",
        "max_transmissions": 5,
        "mean_prr_percent": blind_summary["mean"],
        "std_prr_percent": blind_summary["std"],
        "number_of_runs": blind_summary["n"],
    },
]

summary_csv = ANALYSIS_DIR / "experiment_3_summary.csv"

with summary_csv.open("w", newline="") as file:
    writer = csv.DictWriter(
        file,
        fieldnames=[
            "configuration",
            "max_transmissions",
            "mean_prr_percent",
            "std_prr_percent",
            "number_of_runs",
        ],
    )
    writer.writeheader()
    writer.writerows(summary_rows)


# --------------------------------------------------
# Print results
# --------------------------------------------------

print("\n" + "=" * 65)
print("EXPERIMENT 3 SUMMARY")
print("=" * 65)

print(
    f"No retransmissions:    "
    f"{no_summary['mean']:.4f}% ± {no_summary['std']:.4f}%"
)

print(
    f"Blind retransmissions: "
    f"{blind_summary['mean']:.4f}% ± {blind_summary['std']:.4f}%"
)

print(
    f"Mean paired improvement: "
    f"{improvement_summary['mean']:+.4f} percentage points"
)

print(
    f"Paired improvement SD:  "
    f"{improvement_summary['std']:.4f} percentage points"
)

print(f"Matched runs: {common_runs}")


# --------------------------------------------------
# Graph 1: Mean PRR with standard deviation
# --------------------------------------------------

labels = ["No retransmissions", "Blind retransmissions"]
means = [no_summary["mean"], blind_summary["mean"]]
stds = [no_summary["std"], blind_summary["std"]]

plt.figure(figsize=(8, 5))
plt.bar(
    labels,
    means,
    yerr=stds,
    capsize=7,
    width=0.55,
)
plt.ylabel("Average PRR (%)")
plt.title("Experiment 3: PRR with Standard Deviation")
plt.ylim(0, 105)
plt.grid(axis="y", alpha=0.3)
plt.tight_layout()
plt.savefig(PLOTS_DIR / "experiment_3_mean_prr.png", dpi=300)
plt.close()


# --------------------------------------------------
# Graph 2: Per-run paired PRR comparison
# --------------------------------------------------

plt.figure(figsize=(9, 5))

plt.plot(
    common_runs,
    no_values,
    marker="o",
    label="No retransmissions",
)

plt.plot(
    common_runs,
    blind_values,
    marker="s",
    label="Blind retransmissions",
)

plt.xlabel("Run ID")
plt.ylabel("Average PRR (%)")
plt.title("Experiment 3: PRR Across Matched Runs")
plt.xticks(common_runs)
plt.ylim(0, 105)
plt.grid(alpha=0.3)
plt.legend()
plt.tight_layout()
plt.savefig(PLOTS_DIR / "experiment_3_per_seed_prr.png", dpi=300)
plt.close()


# --------------------------------------------------
# Graph 3: PRR distribution
# --------------------------------------------------

plt.figure(figsize=(8, 5))

plt.boxplot(
    [no_values, blind_values],
    labels=labels,
    showmeans=True,
)

plt.ylabel("Average PRR (%)")
plt.title("Experiment 3: PRR Distribution Across Runs")
plt.ylim(0, 105)
plt.grid(axis="y", alpha=0.3)
plt.tight_layout()
plt.savefig(PLOTS_DIR / "experiment_3_prr_distribution.png", dpi=300)
plt.close()


print("\nGenerated analysis files:")
print(per_seed_csv)
print(summary_csv)

print("\nGenerated plots:")
for plot in sorted(PLOTS_DIR.glob("experiment_3_*.png")):
    print(plot)

print("\nAnalysis completed.")
