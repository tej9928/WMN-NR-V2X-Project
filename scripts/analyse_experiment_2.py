import sqlite3
import csv
import statistics
from pathlib import Path
import matplotlib.pyplot as plt

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent

EXPERIMENT_DIR = PROJECT_ROOT / "experiments" / "experiment_2"

DB_DIR = EXPERIMENT_DIR / "results" / "databases"
ANALYSIS_DIR = EXPERIMENT_DIR / "analysis"
PLOT_DIR = EXPERIMENT_DIR / "results" / "plots"

ANALYSIS_DIR.mkdir(parents=True, exist_ok=True)
PLOT_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_SUFFIX = "-nr-v2x-west-to-east-highway.db"

CONFIGURATIONS = ["random", "sensing"]


def get_run_prr(db_path):
    """Calculate the average transmitter-level PRR for one run."""

    conn = sqlite3.connect(db_path)

    rows = conn.execute(
        "SELECT avrgPrr, numNieb FROM avrgPrr"
    ).fetchall()

    conn.close()

    if not rows:
        raise ValueError(f"No PRR records found in {db_path}")

    prr_values = [row[0] * 100 for row in rows]
    neighbour_counts = [row[1] for row in rows]

    print(
        f"{db_path.name}: "
        f"{len(prr_values)} transmitters, "
        f"average neighbours = "
        f"{statistics.mean(neighbour_counts):.2f}"
    )

    return statistics.mean(prr_values)


def load_configuration_results(configuration):
    """Load PRR results indexed by simulation seed."""

    db_dir = DB_DIR / configuration

    pattern = f"{configuration}_seed*{DATABASE_SUFFIX}"
    databases = sorted(db_dir.glob(pattern))

    run_results = {}

    for db_path in databases:
        try:
            seed_part = db_path.name.split("_seed")[-1]
            seed = int(seed_part.split(DATABASE_SUFFIX)[0])

            run_results[seed] = get_run_prr(db_path)

        except Exception as error:
            print(f"Skipping {db_path.name}: {error}")

    return run_results


def main():

    results = {}

    for configuration in CONFIGURATIONS:

        print(f"\n========== {configuration.upper()} ==========")

        results[configuration] = load_configuration_results(
            configuration
        )

        if not results[configuration]:
            print(f"No valid runs for {configuration}.")

    if any(not results[c] for c in CONFIGURATIONS):
        print("\nCannot compare configurations: results are missing.")
        return

    summary = []

    # Calculate statistics for each configuration
    for configuration in CONFIGURATIONS:

        run_values = list(results[configuration].values())

        mean_prr = statistics.mean(run_values)

        std_prr = (
            statistics.stdev(run_values)
            if len(run_values) > 1 else 0.0
        )

        summary.append({
            "configuration": configuration,
            "successful_runs": len(run_values),
            "mean_prr_percent": mean_prr,
            "std_prr_percent": std_prr
        })

        print(
            f"\n{configuration.upper()}: "
            f"Mean PRR = {mean_prr:.2f}%, "
            f"Std Dev = {std_prr:.2f}%"
        )

    # Paired comparison: compare only seeds available in both configurations
    common_seeds = sorted(
        set(results["random"]) & set(results["sensing"])
    )

    if not common_seeds:
        print("\nNo matching seeds available for paired comparison.")
        return

    differences = [
        results["sensing"][seed] - results["random"][seed]
        for seed in common_seeds
    ]

    mean_difference = statistics.mean(differences)

    std_difference = (
        statistics.stdev(differences)
        if len(differences) > 1 else 0.0
    )

    summary.append({
        "configuration": "sensing_minus_random",
        "successful_runs": len(common_seeds),
        "mean_prr_percent": mean_difference,
        "std_prr_percent": std_difference
    })

    print(
        f"\nPAIRED COMPARISON ({len(common_seeds)} seeds): "
        f"Sensing - Random = {mean_difference:+.2f} "
        f"percentage points, "
        f"Std Dev = {std_difference:.2f}"
    )

    # Save summary CSV
    csv_path = ANALYSIS_DIR / "sensing_prr_summary.csv"

    with open(csv_path, "w", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=summary[0].keys()
        )
        writer.writeheader()
        writer.writerows(summary)

    # Plot mean PRR for both configurations
    plot_rows = summary[:2]

    labels = [row["configuration"] for row in plot_rows]
    means = [row["mean_prr_percent"] for row in plot_rows]
    errors = [row["std_prr_percent"] for row in plot_rows]

    plt.figure(figsize=(8, 5))

    plt.bar(
        labels,
        means,
        yerr=errors,
        capsize=6
    )

    plt.xlabel("Resource Selection Configuration")
    plt.ylabel("Average PRR (%)")
    plt.title("Sensing-Based vs Random Resource Selection")

    plt.ylim(0, 105)
    plt.grid(axis="y", linestyle="--", alpha=0.5)
    plt.tight_layout()

    plot_path = PLOT_DIR / "sensing_vs_random_prr.png"

    plt.savefig(plot_path, dpi=300)
    plt.show()

    print(f"\nCSV saved to: {csv_path}")
    print(f"Plot saved to: {plot_path}")


if __name__ == "__main__":
    main()
