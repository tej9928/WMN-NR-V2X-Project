
import csv
from pathlib import Path
import matplotlib.pyplot as plt

# Project paths
PROJECT_DIR = Path(__file__).resolve().parent.parent
ANALYSIS_DIR = PROJECT_DIR / "experiments" / "experiment_3" / "analysis"

# Input CSV and output graph
CSV_FILE = ANALYSIS_DIR / "experiment_3_per_seed.csv"
OUTPUT_FILE = PROJECT_DIR / "experiments" / "experiment_3" / "results" / "plots" / "experiment_3_cdf_average_prr.png"

no_retx = []
blind_retx = []

# Read per-run average PRR values
with open(CSV_FILE, "r", newline="") as file:
    reader = csv.DictReader(file)

    for row in reader:
        no_retx.append(float(row["no_retx_prr_percent"]))
        blind_retx.append(float(row["blind_retx_prr_percent"]))

# Calculate empirical CDF
def calculate_cdf(values):
    sorted_values = sorted(values)
    n = len(sorted_values)
    cumulative_probability = [(i + 1) / n for i in range(n)]
    return sorted_values, cumulative_probability

x_no, y_no = calculate_cdf(no_retx)
x_blind, y_blind = calculate_cdf(blind_retx)

# Plot
plt.figure(figsize=(9, 6))

plt.step(x_no, y_no, where="post", linewidth=2,
         label="No retransmissions (1 transmission)")

plt.step(x_blind, y_blind, where="post", linewidth=2,
         label="Blind retransmissions (up to 5 transmissions)")

plt.xlabel("Average PRR (%)", fontsize=12)
plt.ylabel("Cumulative Probability", fontsize=12)
plt.title("CDF of Average PRR: Experiment 3", fontsize=14)

plt.xlim(0, 100)
plt.ylim(0, 1.05)
plt.grid(True, linestyle="--", alpha=0.5)
plt.legend()
plt.tight_layout()

plt.savefig(OUTPUT_FILE, dpi=300)
plt.show()

print("CDF graph generated successfully.")
print(f"Input CSV: {CSV_FILE}")
print(f"Output graph: {OUTPUT_FILE}")
print(f"No retransmissions runs: {len(no_retx)}")
print(f"Blind retransmissions runs: {len(blind_retx)}")
