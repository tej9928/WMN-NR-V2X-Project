#!/usr/bin/env python3
"""
Analyse Experiment 4: 3GPP TS 22.186, R.5.2-004 vehicle platooning.

Data source: the `pktTxRx` table written by nr-v2x-west-to-east-highway
(application-level Tx trace on the leader, Rx trace on each follower).

Databases are named  vehicle_platooning_tx<N>_rri<MS>_run<K>-<example>.db
and are grouped by (max PSSCH tx, reservation period). For each group the
script computes, over every expected leader -> follower delivery:
  * PRR                   = delivered / expected
  * latency               = rx time - tx time, same sequence number (ms)
  * deadline reliability  = delivered within the deadline / expected
`expected` = (messages sent) x (number of followers), so lost packets stay in
the denominator. Each group is compared with the R.5.2-004 targets
(25 ms, 90 %), and a cross-group comparison is written when there are several.

Usage:
    python3 analyse_vehicle_platooning.py
    python3 analyse_vehicle_platooning.py --rri 0 20          # only these RRIs
    python3 analyse_vehicle_platooning.py --db-dir /path/to/databases --gap 20
"""

from __future__ import annotations

import argparse
import csv
import re
import sqlite3
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

DEFAULT_EXPERIMENT_DIR = (
    Path(__file__).resolve().parents[1] / "experiments" / "experiment_4_vehicle_platooning"
)
TABLE = "pktTxRx"
NAME_RE = re.compile(r"_tx(\d+)_rri(\d+)_run(\d+)")

# two-sided 95 % Student t critical values for df = 1..30
T_975 = [
    12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228,
    2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
    2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042,
]


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def percentile(values, pct):
    if not values:
        return None
    ordered = sorted(values)
    k = (len(ordered) - 1) * pct / 100.0
    lo = int(k)
    hi = min(lo + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)


def mean_sd_ci(values):
    if not values:
        return None, None, None
    n = len(values)
    mean = statistics.mean(values)
    if n == 1:
        return mean, 0.0, 0.0
    sd = statistics.stdev(values)
    t = T_975[n - 2] if n - 1 <= len(T_975) else 1.96
    return mean, sd, t * sd / (n ** 0.5)


def pick_column(columns, candidates, override):
    if override:
        if override not in columns:
            raise RuntimeError(f"column '{override}' not in {sorted(columns)}")
        return override
    lowered = {c.lower(): c for c in columns}
    for cand in candidates:
        if cand.lower() in lowered:
            return lowered[cand.lower()]
    return None


def fmt(value, spec=".3f"):
    return "n/a" if value is None else format(value, spec)


def write_csv(path, rows, fields):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k) for k in fields})


# ---------------------------------------------------------------------------
# one database
# ---------------------------------------------------------------------------
def analyse_database(db_path, args):
    connection = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        columns = [r[1] for r in connection.execute(f"PRAGMA table_info({TABLE})")]
        if not columns:
            tables = [r[0] for r in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
            raise RuntimeError(f"table '{TABLE}' not found; available: {tables}")

        time_col = pick_column(columns, ["timeSec", "time_sec", "time", "timeNs"], args.time_col)
        type_col = pick_column(columns, ["txRx", "txrx", "type"], args.type_col)
        seq_col = pick_column(columns, ["pktSeqNum", "seqNum", "seq", "seqNo", "sequence"], args.seq_col)
        node_col = pick_column(columns, ["nodeId", "node_id", "node"], args.node_col)
        missing = [n for n, c in (("time", time_col), ("tx/rx", type_col),
                                  ("sequence", seq_col), ("node", node_col)) if c is None]
        if missing:
            raise RuntimeError(f"cannot detect {missing} column(s); {TABLE} has {columns}")

        scale = 1e-9 if time_col.lower().endswith("ns") else 1.0
        rows = connection.execute(
            f'SELECT "{time_col}", "{type_col}", "{node_col}", "{seq_col}" FROM {TABLE}'
        ).fetchall()

        kpi_prr = None
        try:
            vals = [r[0] for r in connection.execute("SELECT avrgPrr FROM avrgPrr")]
            if vals:
                kpi_prr = 100.0 * statistics.mean(vals)
        except sqlite3.Error:
            pass
    finally:
        connection.close()

    tx_time = {}
    tx_nodes = set()
    rx = {}  # node -> {seq: time}
    for t, kind, node, seq in rows:
        kind = str(kind).strip().lower()
        if kind == "tx":
            tx_nodes.add(node)
            tx_time.setdefault(seq, float(t) * scale)
        elif kind == "rx":
            rx.setdefault(node, {}).setdefault(seq, float(t) * scale)

    if len(tx_nodes) != 1:
        raise RuntimeError(f"expected exactly one transmitting node (the leader), got {sorted(tx_nodes)}")
    if not tx_time:
        raise RuntimeError("no transmitted packets recorded")
    leader = next(iter(tx_nodes))
    rx.pop(leader, None)

    # Follower 1 is closest to the leader. The leader is the front vehicle, so
    # followers have lower node ids: sort descending.
    nodes = sorted(rx, reverse=True)
    if len(nodes) != args.followers:
        print(f"  warning: {db_path.name}: {len(nodes)} receiving nodes seen, "
              f"expected {args.followers}; missing followers count as 0 delivered")

    sent = len(tx_time)
    followers = []
    for rank, node in enumerate(nodes, start=1):
        latencies = []
        for seq, rx_t in rx[node].items():
            if seq not in tx_time:
                continue
            latency_ms = (rx_t - tx_time[seq]) * 1000.0
            if latency_ms < 0:
                print(f"  warning: {db_path.name}: negative latency dropped (node {node}, seq {seq})")
                continue
            latencies.append(latency_ms)
        followers.append({
            "rank": rank,
            "sent": sent,
            "delivered": len(latencies),
            "timely": sum(1 for x in latencies if x <= args.deadline_ms),
            "latencies": latencies,
        })

    expected = sent * args.followers
    delivered = sum(f["delivered"] for f in followers)
    timely = sum(f["timely"] for f in followers)
    all_lat = [x for f in followers for x in f["latencies"]]

    return {
        "run_id": int(NAME_RE.search(db_path.name).group(3)),
        "database": db_path.name,
        "messages_sent": sent,
        "expected_deliveries": expected,
        "received_deliveries": delivered,
        "timely_deliveries": timely,
        "prr_percent": 100.0 * delivered / expected,
        "deadline_reliability_percent": 100.0 * timely / expected,
        "mean_latency_ms": statistics.mean(all_lat) if all_lat else None,
        "median_latency_ms": statistics.median(all_lat) if all_lat else None,
        "p95_latency_ms": percentile(all_lat, 95),
        "p99_latency_ms": percentile(all_lat, 99),
        "max_latency_ms": max(all_lat) if all_lat else None,
        "v2xkpi_prr_200m_percent": kpi_prr,
        "_followers": followers,
        "_latencies": all_lat,
    }


# ---------------------------------------------------------------------------
# one group of runs (same tx count and reservation period)
# ---------------------------------------------------------------------------
def summarise_group(label, tx, rri, results, args):
    def agg(key):
        return mean_sd_ci([r[key] for r in results if r[key] is not None])

    prr_m, prr_sd, _ = agg("prr_percent")
    rel_m, rel_sd, rel_ci = agg("deadline_reliability_percent")
    lat_m, lat_sd, _ = agg("mean_latency_ms")
    p95_m, p95_sd, _ = agg("p95_latency_ms")
    p99_m, p99_sd, _ = agg("p99_latency_ms")

    ranks = sorted({f["rank"] for r in results for f in r["_followers"]})
    per_follower = []
    for rank in ranks:
        rel_vals, prr_vals, lat = [], [], []
        for r in results:
            f = next((x for x in r["_followers"] if x["rank"] == rank), None)
            if f is None:
                rel_vals.append(0.0)
                prr_vals.append(0.0)
                continue
            rel_vals.append(100.0 * f["timely"] / f["sent"])
            prr_vals.append(100.0 * f["delivered"] / f["sent"])
            lat.extend(f["latencies"])
        fm, fsd, fci = mean_sd_ci(rel_vals)
        pm, psd, _ = mean_sd_ci(prr_vals)
        per_follower.append({
            "reservation_period_ms": rri,
            "follower": rank,
            "distance_m": rank * args.gap,
            "runs": len(rel_vals),
            "mean_prr_percent": pm,
            "std_prr_percent": psd,
            "mean_deadline_reliability_percent": fm,
            "std_deadline_reliability_percent": fsd,
            "ci95_deadline_reliability_percent": fci,
            "mean_latency_ms": statistics.mean(lat) if lat else None,
            "p95_latency_ms": percentile(lat, 95),
            "p99_latency_ms": percentile(lat, 99),
            "meets_reliability_target": "YES" if fm >= args.target_reliability else "NO",
        })

    met = rel_m >= args.target_reliability and all(
        f["meets_reliability_target"] == "YES" for f in per_follower)

    return {
        "label": label,
        "tx": tx,
        "rri": rri,
        "results": results,
        "per_follower": per_follower,
        "all_latencies": [x for r in results for x in r["_latencies"]],
        "total_expected": sum(r["expected_deliveries"] for r in results),
        "met": met,
        "summary": {
            "application": "Vehicle platooning (R.5.2-004)",
            "max_pssch_tx": tx,
            "reservation_period_ms": rri,
            "payload_bytes": args.payload_bytes,
            "messages_per_second": args.msg_rate,
            "deadline_ms": args.deadline_ms,
            "target_reliability_percent": args.target_reliability,
            "runs": len(results),
            "mean_prr_percent": prr_m,
            "std_prr_percent": prr_sd,
            "mean_deadline_reliability_percent": rel_m,
            "std_deadline_reliability_percent": rel_sd,
            "ci95_deadline_reliability_percent": rel_ci,
            "mean_of_run_mean_latency_ms": lat_m,
            "std_of_run_mean_latency_ms": lat_sd,
            "mean_of_run_p95_latency_ms": p95_m,
            "std_of_run_p95_latency_ms": p95_sd,
            "mean_of_run_p99_latency_ms": p99_m,
            "std_of_run_p99_latency_ms": p99_sd,
            "meets_reliability_target": "YES" if met else "NO",
        },
    }


def rri_name(rri):
    return "dynamic (RRI 0)" if rri == 0 else f"RRI {rri} ms"


def write_group_outputs(group, args, out_dir, plot_dir):
    results = group["results"]
    label = group["label"]
    per_run_fields = [
        "run_id", "database", "messages_sent", "expected_deliveries", "received_deliveries",
        "timely_deliveries", "prr_percent", "deadline_reliability_percent", "mean_latency_ms",
        "median_latency_ms", "p95_latency_ms", "p99_latency_ms", "max_latency_ms",
        "v2xkpi_prr_200m_percent",
    ]
    write_csv(out_dir / f"vehicle_platooning_{label}_per_run.csv", results, per_run_fields)
    pf = group["per_follower"]
    write_csv(out_dir / f"vehicle_platooning_{label}_per_follower.csv", pf, list(pf[0]))
    write_csv(out_dir / f"vehicle_platooning_{label}_summary.csv",
              [group["summary"]], list(group["summary"]))

    title_tag = f"{rri_name(group['rri'])}, max tx {group['tx']}"

    # per-run PRR and deadline reliability
    x = list(range(len(results)))
    plt.figure(figsize=(9, 5))
    plt.plot(x, [r["prr_percent"] for r in results], marker="o", label="PRR")
    plt.plot(x, [r["deadline_reliability_percent"] for r in results], marker="s",
             label=f"Deliveries within {args.deadline_ms:g} ms")
    plt.axhline(args.target_reliability, linestyle="--", color="green",
                label=f"Target ({args.target_reliability:g}%)")
    plt.xticks(x, [str(r["run_id"]) for r in results])
    plt.xlabel("RngRun")
    plt.ylabel("Percentage (%)")
    plt.title(f"PRR and deadline-aware reliability ({title_tag})")
    plt.ylim(0, 105)
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(plot_dir / f"vehicle_platooning_{label}_reliability.png", dpi=200)
    plt.close()

    # delivery ratio vs latency bound
    if group["all_latencies"]:
        ordered = sorted(group["all_latencies"])
        ratio = [(i + 1) / group["total_expected"] * 100 for i in range(len(ordered))]
        plt.figure(figsize=(9, 5))
        plt.step(ordered, ratio, where="post", label="All followers")
        plt.axvline(args.deadline_ms, linestyle="--", color="red", label=f"Deadline ({args.deadline_ms:g} ms)")
        plt.axhline(args.target_reliability, linestyle=":", color="green",
                    label=f"Target ({args.target_reliability:g}%)")
        plt.xlabel("Application-level latency (ms)")
        plt.ylabel("Expected deliveries received within bound (%)")
        plt.title(f"Delivery ratio vs latency bound ({title_tag})")
        plt.xlim(left=0)
        plt.ylim(0, 105)
        plt.grid(True, alpha=0.3)
        plt.legend()
        plt.tight_layout()
        plt.savefig(plot_dir / f"vehicle_platooning_{label}_latency_cdf.png", dpi=200)
        plt.close()

    # per follower
    fx = list(range(len(pf)))
    width = 0.38
    plt.figure(figsize=(9, 5))
    plt.bar([i - width / 2 for i in fx], [f["mean_prr_percent"] for f in pf], width,
            yerr=[f["std_prr_percent"] for f in pf], capsize=4, label="PRR")
    plt.bar([i + width / 2 for i in fx], [f["mean_deadline_reliability_percent"] for f in pf], width,
            yerr=[f["ci95_deadline_reliability_percent"] for f in pf], capsize=4,
            label=f"Within {args.deadline_ms:g} ms")
    plt.axhline(args.target_reliability, linestyle=":", color="green", label=f"Target ({args.target_reliability:g}%)")
    plt.xticks(fx, [f"F{f['follower']}\n{f['distance_m']:g} m" for f in pf])
    plt.ylabel("Percentage (%)")
    plt.title(f"Leader to follower links ({title_tag})")
    plt.ylim(0, 105)
    plt.grid(True, axis="y", alpha=0.3)
    plt.legend(loc="lower left")
    plt.tight_layout()
    plt.savefig(plot_dir / f"vehicle_platooning_{label}_per_follower.png", dpi=200)
    plt.close()


def print_group(group, args):
    s = group["summary"]
    print(f"\n=== R.5.2-004 SUMMARY: {rri_name(group['rri'])}, max PSSCH tx {group['tx']} ===")
    print(f"Runs:                         {s['runs']}")
    print(f"Mean PRR:                     {s['mean_prr_percent']:.2f}% +/- {s['std_prr_percent']:.2f}%")
    print(f"Mean deadline reliability:    {s['mean_deadline_reliability_percent']:.2f}% "
          f"+/- {s['std_deadline_reliability_percent']:.2f}% "
          f"(95% CI +/- {s['ci95_deadline_reliability_percent']:.2f})")
    print(f"Mean of run mean latencies:   {fmt(s['mean_of_run_mean_latency_ms'])} ms "
          f"+/- {fmt(s['std_of_run_mean_latency_ms'])} ms")
    print(f"Mean of run P95 / P99:        {fmt(s['mean_of_run_p95_latency_ms'])} / "
          f"{fmt(s['mean_of_run_p99_latency_ms'])} ms")
    for f in group["per_follower"]:
        print(f"  Follower {f['follower']} ({f['distance_m']:g} m): "
              f"PRR={f['mean_prr_percent']:.2f}%  within deadline={f['mean_deadline_reliability_percent']:.2f}%  "
              f"-> {f['meets_reliability_target']}")
    print(f"Requirement ({args.target_reliability:.0f}% within {args.deadline_ms:g} ms) met: "
          f"{'YES' if group['met'] else 'NO'} (overall and every follower)")


# ---------------------------------------------------------------------------
# comparison across groups
# ---------------------------------------------------------------------------
def write_comparison(groups, args, out_dir, plot_dir):
    fields = [
        "max_pssch_tx", "reservation_period_ms", "runs", "mean_prr_percent",
        "mean_deadline_reliability_percent", "std_deadline_reliability_percent",
        "ci95_deadline_reliability_percent", "mean_of_run_mean_latency_ms",
        "mean_of_run_p95_latency_ms", "mean_of_run_p99_latency_ms", "meets_reliability_target",
    ]
    write_csv(out_dir / "vehicle_platooning_comparison.csv", [g["summary"] for g in groups], fields)

    names = [f"{rri_name(g['rri'])}\ntx{g['tx']}" for g in groups]
    x = list(range(len(groups)))

    # reliability vs reservation period
    width = 0.38
    plt.figure(figsize=(max(8, 1.6 * len(groups) + 3), 5))
    plt.bar([i - width / 2 for i in x], [g["summary"]["mean_prr_percent"] for g in groups],
            width, label="PRR")
    plt.bar([i + width / 2 for i in x], [g["summary"]["mean_deadline_reliability_percent"] for g in groups],
            width, yerr=[g["summary"]["ci95_deadline_reliability_percent"] for g in groups],
            capsize=4, label=f"Within {args.deadline_ms:g} ms (95% CI)")
    plt.axhline(args.target_reliability, linestyle=":", color="green", label=f"Target ({args.target_reliability:g}%)")
    plt.xticks(x, names)
    plt.ylabel("Percentage (%)")
    plt.title("R.5.2-004: effect of the reservation period")
    plt.ylim(0, 105)
    plt.grid(True, axis="y", alpha=0.3)
    plt.legend(loc="lower left")
    plt.tight_layout()
    plt.savefig(plot_dir / "vehicle_platooning_comparison_reliability.png", dpi=200)
    plt.close()

    # latency (log scale: baseline is hundreds of ms, good settings are few ms)
    plt.figure(figsize=(max(8, 1.6 * len(groups) + 3), 5))
    w = 0.27
    for off, key, lab in ((-w, "mean_of_run_mean_latency_ms", "Mean"),
                          (0, "mean_of_run_p95_latency_ms", "P95"),
                          (w, "mean_of_run_p99_latency_ms", "P99")):
        plt.bar([i + off for i in x], [g["summary"][key] or 0 for g in groups], w, label=lab)
    plt.axhline(args.deadline_ms, linestyle="--", color="red", label=f"Deadline ({args.deadline_ms:g} ms)")
    plt.yscale("log")
    plt.xticks(x, names)
    plt.ylabel("Latency (ms, log scale)")
    plt.title("R.5.2-004: latency by reservation period")
    plt.grid(True, axis="y", alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(plot_dir / "vehicle_platooning_comparison_latency.png", dpi=200)
    plt.close()

    # overlaid delivery-ratio curves
    plt.figure(figsize=(9, 5))
    for g in groups:
        if not g["all_latencies"]:
            continue
        ordered = sorted(g["all_latencies"])
        ratio = [(i + 1) / g["total_expected"] * 100 for i in range(len(ordered))]
        plt.step(ordered, ratio, where="post", label=f"{rri_name(g['rri'])}, tx{g['tx']}")
    plt.axvline(args.deadline_ms, linestyle="--", color="red", label=f"Deadline ({args.deadline_ms:g} ms)")
    plt.axhline(args.target_reliability, linestyle=":", color="green", label=f"Target ({args.target_reliability:g}%)")
    plt.xscale("log")
    plt.xlabel("Application-level latency (ms, log scale)")
    plt.ylabel("Expected deliveries received within bound (%)")
    plt.title("R.5.2-004: delivery ratio vs latency bound")
    plt.ylim(0, 105)
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(plot_dir / "vehicle_platooning_comparison_cdf.png", dpi=200)
    plt.close()

    print("\n=== COMPARISON ===")
    print(f"{'setting':22s} {'runs':>4s} {'PRR %':>8s} {'<=deadline %':>13s} {'mean ms':>9s} {'P95 ms':>9s}  met")
    for g in groups:
        s = g["summary"]
        print(f"{rri_name(g['rri']) + ', tx' + str(g['tx']):22s} {s['runs']:4d} {s['mean_prr_percent']:8.2f} "
              f"{s['mean_deadline_reliability_percent']:13.2f} {fmt(s['mean_of_run_mean_latency_ms'], '.1f'):>9s} "
              f"{fmt(s['mean_of_run_p95_latency_ms'], '.1f'):>9s}  {s['meets_reliability_target']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--db-dir", type=Path, default=DEFAULT_EXPERIMENT_DIR / "results" / "databases")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_EXPERIMENT_DIR / "analysis")
    parser.add_argument("--plot-dir", type=Path, default=None, help="default: <output-dir>/../results/plots")
    parser.add_argument("--rri", type=int, nargs="+", help="only analyse these reservation periods (ms)")
    parser.add_argument("--tx", type=int, nargs="+", help="only analyse these max-PSSCH-tx values")
    parser.add_argument("--deadline-ms", type=float, default=25.0)
    parser.add_argument("--target-reliability", type=float, default=90.0)
    parser.add_argument("--followers", type=int, default=4)
    parser.add_argument("--gap", type=float, default=20.0, help="inter-vehicle distance in m (labels only)")
    parser.add_argument("--payload-bytes", type=int, default=400, help="label for the summary CSV")
    parser.add_argument("--msg-rate", type=int, default=30, help="label for the summary CSV")
    parser.add_argument("--time-col")
    parser.add_argument("--type-col")
    parser.add_argument("--seq-col")
    parser.add_argument("--node-col")
    args = parser.parse_args()

    if not 0 <= args.target_reliability <= 100:
        parser.error("--target-reliability must be between 0 and 100")
    if args.deadline_ms <= 0:
        parser.error("--deadline-ms must be positive")

    plot_dir = args.plot_dir or (args.output_dir.parent / "results" / "plots")
    db_files = []
    for path in sorted(args.db_dir.glob("vehicle_platooning_*.db")):
        m = NAME_RE.search(path.name)
        if not m:
            print(f"Ignoring {path.name}: name does not match _tx<N>_rri<MS>_run<K>", file=sys.stderr)
            continue
        tx, rri = int(m.group(1)), int(m.group(2))
        if args.rri and rri not in args.rri:
            continue
        if args.tx and tx not in args.tx:
            continue
        db_files.append((tx, rri, path))
    if not db_files:
        print(f"ERROR: no matching vehicle_platooning_tx*_rri*_run*.db files in {args.db_dir}", file=sys.stderr)
        return 2

    args.output_dir.mkdir(parents=True, exist_ok=True)
    plot_dir.mkdir(parents=True, exist_ok=True)

    grouped = defaultdict(list)
    for tx, rri, path in db_files:
        try:
            result = analyse_database(path, args)
        except Exception as exc:  # keep going with the remaining runs
            print(f"Skipping {path.name}: {exc}", file=sys.stderr)
            continue
        grouped[(tx, rri)].append(result)
        print(f"tx{tx} RRI {rri:>3} run {result['run_id']:>3} | sent={result['messages_sent']} | "
              f"PRR={result['prr_percent']:.2f}% | within {args.deadline_ms:g} ms="
              f"{result['deadline_reliability_percent']:.2f}% | mean latency={fmt(result['mean_latency_ms'])} ms"
              + (f" | v2xKPI PRR(200 m)={result['v2xkpi_prr_200m_percent']:.2f}%"
                 if result["v2xkpi_prr_200m_percent"] is not None else ""))
    if not grouped:
        print("ERROR: no run could be analysed", file=sys.stderr)
        return 2

    groups = []
    for (tx, rri) in sorted(grouped, key=lambda k: (k[0], k[1])):
        results = sorted(grouped[(tx, rri)], key=lambda r: r["run_id"])
        group = summarise_group(f"tx{tx}_rri{rri}", tx, rri, results, args)
        write_group_outputs(group, args, args.output_dir, plot_dir)
        print_group(group, args)
        groups.append(group)

    if len(groups) > 1:
        write_comparison(groups, args, args.output_dir, plot_dir)

    print(f"\nCSVs:  {args.output_dir}\nPlots: {plot_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
