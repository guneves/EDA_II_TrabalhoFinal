"""Run and consolidate the experimental workload required by the assignment."""

from __future__ import annotations

import argparse
import csv
import math
import random
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from linear_hash import LinearHash


PAGE_SIZES = (10, 50, 100)
ALPHA_VALUES = (0.60, 0.75, 0.90)
DEFAULT_SEED = 224116475
DEFAULT_SEED_COUNT = 5
KEY_SPACE = 900_000_000

META_FIELDS = [
    "page_size",
    "alpha_max",
    "records",
    "successful_searches",
    "unsuccessful_searches",
    "seed_count",
    "seeds",
]

RAW_META_FIELDS = [
    "page_size",
    "alpha_max",
    "seed",
    "records",
    "successful_searches",
    "unsuccessful_searches",
]

AGGREGATED_METRICS = [
    "avg_success_accesses",
    "median_success_accesses",
    "p90_success_accesses",
    "p95_success_accesses",
    "max_success_accesses",
    "avg_failure_accesses",
    "median_failure_accesses",
    "p90_failure_accesses",
    "p95_failure_accesses",
    "max_failure_accesses",
    "primary_pages",
    "overflow_pages",
    "total_pages",
    "space_utilization",
    "overflow_percentage",
    "split_count",
    "insert_page_accesses",
    "avg_insert_accesses",
    "avg_overflow_chain_length",
    "median_overflow_chain_length",
    "p95_overflow_chain_length",
    "max_overflow_chain_length",
    "nonempty_overflow_chain_percentage",
    "overflow_chain_len0_pct",
    "overflow_chain_len1_pct",
    "overflow_chain_len2_pct",
    "overflow_chain_len3_pct",
    "overflow_chain_len4plus_pct",
    "insert_seconds",
    "success_search_seconds",
    "failure_search_seconds",
]

TEXT_FIELDS = ["overflow_chain_length_distribution_pct"]


def generate_absent_keys(rng: random.Random, present: set[int], amount: int) -> list[int]:
    absent: list[int] = []
    used: set[int] = set()
    while len(absent) < amount:
        candidate = rng.randrange(1_000_000_000, 2_000_000_000)
        if candidate not in present and candidate not in used:
            absent.append(candidate)
            used.add(candidate)
    return absent


def percentile(values: list[int] | list[float], q: float) -> float:
    if not values:
        raise ValueError("percentile requires at least one value")
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    position = (len(ordered) - 1) * q
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return float(ordered[lower])
    fraction = position - lower
    return float(ordered[lower] * (1 - fraction) + ordered[upper] * fraction)


def summarize_accesses(values: list[int]) -> dict[str, float]:
    return {
        "avg": statistics.fmean(values),
        "median": statistics.median(values),
        "p90": percentile(values, 0.90),
        "p95": percentile(values, 0.95),
        "max": max(values),
    }


def t_critical_95(sample_size: int) -> float:
    """Two-sided t critical value for a 95% confidence interval."""

    table = {
        2: 12.706,
        3: 4.303,
        4: 3.182,
        5: 2.776,
        6: 2.571,
        7: 2.447,
        8: 2.365,
        9: 2.306,
        10: 2.262,
        11: 2.228,
        12: 2.201,
        13: 2.179,
        14: 2.160,
        15: 2.145,
        16: 2.131,
        17: 2.120,
        18: 2.110,
        19: 2.101,
        20: 2.093,
        21: 2.086,
        22: 2.080,
        23: 2.074,
        24: 2.069,
        25: 2.064,
        26: 2.060,
        27: 2.056,
        28: 2.052,
        29: 2.048,
        30: 2.045,
    }
    if sample_size <= 1:
        return 0.0
    if sample_size <= 30:
        return table[sample_size]
    return 1.96


def mean_std_ci95(values: list[float]) -> tuple[float, float, float]:
    mean = statistics.fmean(values)
    if len(values) <= 1:
        return mean, 0.0, 0.0
    std = statistics.stdev(values)
    ci95 = t_critical_95(len(values)) * std / math.sqrt(len(values))
    return mean, std, ci95


def format_distribution(distribution: dict[int, float]) -> str:
    return ";".join(
        f"{length}={percentage:.4f}"
        for length, percentage in sorted(distribution.items())
    )


def overflow_distribution_percentages(lengths: list[int]) -> dict[int, float]:
    if not lengths:
        return {}
    counts = Counter(lengths)
    total = len(lengths)
    return {
        length: 100.0 * count / total
        for length, count in sorted(counts.items())
    }


def chain_metric_summary(table: LinearHash) -> dict[str, float | str]:
    lengths = table.overflow_chain_lengths()
    bucket_count = len(lengths)
    distribution = overflow_distribution_percentages(lengths)
    return {
        "avg_overflow_chain_length": statistics.fmean(lengths),
        "median_overflow_chain_length": statistics.median(lengths),
        "p95_overflow_chain_length": percentile(lengths, 0.95),
        "max_overflow_chain_length": max(lengths),
        "nonempty_overflow_chain_percentage": 100.0
        * sum(length > 0 for length in lengths)
        / bucket_count,
        "overflow_chain_len0_pct": 100.0 * sum(length == 0 for length in lengths) / bucket_count,
        "overflow_chain_len1_pct": 100.0 * sum(length == 1 for length in lengths) / bucket_count,
        "overflow_chain_len2_pct": 100.0 * sum(length == 2 for length in lengths) / bucket_count,
        "overflow_chain_len3_pct": 100.0 * sum(length == 3 for length in lengths) / bucket_count,
        "overflow_chain_len4plus_pct": 100.0
        * sum(length >= 4 for length in lengths)
        / bucket_count,
        "overflow_chain_length_distribution_pct": format_distribution(distribution),
    }


def run_one(page_size: int, alpha_max: float, seed: int, records: int, searches: int) -> dict[str, float | int | str]:
    key_rng = random.Random(seed)
    query_rng = random.Random(seed * 1_000_003 + page_size * 1_009 + int(alpha_max * 10_000))
    keys = key_rng.sample(range(1, max(KEY_SPACE, records * 20)), records)
    table = LinearHash(page_capacity=page_size, alpha_max=alpha_max)

    insert_started = time.perf_counter()
    for key in keys:
        inserted = table.insert(key)
        if not inserted:
            raise RuntimeError("generated duplicate key")
    insert_seconds = time.perf_counter() - insert_started

    table.validate(keys)
    insert_accesses = table.page_accesses

    present = set(keys)
    existing_queries = query_rng.sample(keys, searches)
    absent_queries = generate_absent_keys(query_rng, present, searches)

    table.reset_access_counter()
    success_started = time.perf_counter()
    success_results = [table.search(key) for key in existing_queries]
    success_seconds = time.perf_counter() - success_started
    if any(not result.found for result in success_results):
        raise RuntimeError("present key unexpectedly missing")
    success_accesses = [result.page_accesses for result in success_results]

    failure_started = time.perf_counter()
    failure_results = [table.search(key) for key in absent_queries]
    failure_seconds = time.perf_counter() - failure_started
    if any(result.found for result in failure_results):
        raise RuntimeError("absent key unexpectedly found")
    failure_accesses = [result.page_accesses for result in failure_results]

    success = summarize_accesses(success_accesses)
    failure = summarize_accesses(failure_accesses)

    row: dict[str, float | int | str] = {
        "page_size": page_size,
        "alpha_max": alpha_max,
        "seed": seed,
        "records": len(keys),
        "successful_searches": searches,
        "unsuccessful_searches": searches,
        "avg_success_accesses": success["avg"],
        "median_success_accesses": success["median"],
        "p90_success_accesses": success["p90"],
        "p95_success_accesses": success["p95"],
        "max_success_accesses": success["max"],
        "avg_failure_accesses": failure["avg"],
        "median_failure_accesses": failure["median"],
        "p90_failure_accesses": failure["p90"],
        "p95_failure_accesses": failure["p95"],
        "max_failure_accesses": failure["max"],
        "primary_pages": table.primary_pages,
        "overflow_pages": table.overflow_pages,
        "total_pages": table.total_pages,
        "space_utilization": table.space_utilization,
        "overflow_percentage": table.overflow_percentage,
        "split_count": table.split_count,
        "insert_page_accesses": insert_accesses,
        "avg_insert_accesses": insert_accesses / len(keys),
        "insert_seconds": insert_seconds,
        "success_search_seconds": success_seconds,
        "failure_search_seconds": failure_seconds,
    }
    row.update(chain_metric_summary(table))
    return row


def aggregate_distribution(rows: list[dict[str, float | int | str]]) -> str:
    distributions: list[dict[int, float]] = []
    lengths: set[int] = set()
    for row in rows:
        distribution: dict[int, float] = {}
        for item in str(row["overflow_chain_length_distribution_pct"]).split(";"):
            length, percentage = item.split("=")
            distribution[int(length)] = float(percentage)
        distributions.append(distribution)
        lengths.update(distribution)

    averaged = {
        length: statistics.fmean(distribution.get(length, 0.0) for distribution in distributions)
        for length in lengths
    }
    return format_distribution(averaged)


def aggregate_runs(rows: list[dict[str, float | int | str]], seeds: tuple[int, ...]) -> dict[str, float | int | str]:
    if not rows:
        raise ValueError("cannot aggregate an empty row list")

    first = rows[0]
    summary: dict[str, float | int | str] = {
        "page_size": first["page_size"],
        "alpha_max": first["alpha_max"],
        "records": first["records"],
        "successful_searches": first["successful_searches"],
        "unsuccessful_searches": first["unsuccessful_searches"],
        "seed_count": len(seeds),
        "seeds": ";".join(str(seed) for seed in seeds),
    }

    for metric in AGGREGATED_METRICS:
        values = [float(row[metric]) for row in rows]
        mean, std, ci95 = mean_std_ci95(values)
        summary[metric] = mean
        summary[f"{metric}_std"] = std
        summary[f"{metric}_ci95"] = ci95

    summary["overflow_chain_length_distribution_pct"] = aggregate_distribution(rows)
    return summary


def parse_seeds(seed: int, seed_count: int, seeds_text: str | None) -> tuple[int, ...]:
    if seeds_text:
        seeds = tuple(int(part.strip()) for part in seeds_text.split(",") if part.strip())
    else:
        if seed_count <= 0:
            raise ValueError("--seed-count must be positive")
        seeds = tuple(seed + offset for offset in range(seed_count))
    if not seeds:
        raise ValueError("at least one seed is required")
    return seeds


def metric_fieldnames() -> list[str]:
    names = []
    for metric in AGGREGATED_METRICS:
        names.extend([metric, f"{metric}_std", f"{metric}_ci95"])
    return names


def write_csv(path: Path, rows: list[dict[str, float | int | str]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--records", type=int, default=100_000)
    parser.add_argument("--searches", type=int, default=5_000)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--seed-count", type=int, default=DEFAULT_SEED_COUNT)
    parser.add_argument("--seeds", default=None, help="Comma-separated seed list. Overrides --seed-count.")
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "results.csv")
    parser.add_argument("--raw-output", type=Path, default=ROOT / "data" / "results_by_seed.csv")
    args = parser.parse_args()

    seeds = parse_seeds(args.seed, args.seed_count, args.seeds)
    raw_rows: list[dict[str, float | int | str]] = []
    consolidated_rows: list[dict[str, float | int | str]] = []

    for page_size in PAGE_SIZES:
        for alpha_max in ALPHA_VALUES:
            config_rows = []
            for seed in seeds:
                print(f"Running P={page_size}, alpha_max={alpha_max:.2f}, seed={seed}")
                row = run_one(page_size, alpha_max, seed, args.records, args.searches)
                raw_rows.append(row)
                config_rows.append(row)
            consolidated_rows.append(aggregate_runs(config_rows, seeds))

    write_csv(
        args.raw_output,
        raw_rows,
        RAW_META_FIELDS + AGGREGATED_METRICS + TEXT_FIELDS,
    )
    write_csv(
        args.output,
        consolidated_rows,
        META_FIELDS + metric_fieldnames() + TEXT_FIELDS,
    )

    print(f"Wrote {args.output}")
    print(f"Wrote {args.raw_output}")


if __name__ == "__main__":
    main()
