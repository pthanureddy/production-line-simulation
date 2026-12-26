"""Compare scenarios with paired replications and export auditable results."""

import csv
from dataclasses import asdict
import json
from pathlib import Path
from random import Random
from statistics import mean, quantiles

from .config import Study
from .model import run_line


def _mean_cycle(rows: list[dict]) -> float | None:
    values = [row["mean_cycle_minutes"] for row in rows if row["mean_cycle_minutes"] is not None]
    return mean(values) if values else None


def _paired_interval(differences: list[float]) -> list[float]:
    rng = Random(42)
    samples = [mean(rng.choices(differences, k=len(differences))) for _ in range(2000)]
    percentiles = quantiles(samples, n=1000, method="inclusive")
    return [percentiles[24], percentiles[974]]


def compare(study: Study, replications: int, first_seed: int) -> dict:
    if replications < 2:
        raise ValueError("Paired comparison requires at least two replications")
    seeds = list(range(first_seed, first_seed + replications))
    results = []
    summaries = []
    baseline = [run_line(study, study.scenarios[0], seed) for seed in seeds]
    for scenario in study.scenarios:
        rows = baseline if scenario.name == "baseline" else [run_line(study, scenario, seed) for seed in seeds]
        results.extend(rows)
        differences = [
            treatment["throughput_per_hour"] - control["throughput_per_hour"]
            for treatment, control in zip(rows, baseline, strict=True)
        ]
        summaries.append({
            "scenario": scenario.name,
            "mean_throughput_per_hour": mean(row["throughput_per_hour"] for row in rows),
            "mean_cycle_minutes": _mean_cycle(rows),
            "mean_wip": mean(row["mean_wip"] for row in rows),
            "mean_missed_releases": mean(row["missed_releases"] for row in rows),
            "paired_throughput_delta_per_hour": mean(differences),
            "paired_throughput_bootstrap_95_interval": _paired_interval(differences),
        })
    return {
        "horizon_minutes": study.horizon,
        "warmup_minutes": study.warmup,
        "arrival_interval_minutes": study.arrival_interval,
        "scenario_definitions": {
            scenario.name: [
                {**asdict(station), "service_minutes": list(station.service_minutes)}
                for station in scenario.stations
            ]
            for scenario in study.scenarios
        },
        "seeds": seeds,
        "summaries": summaries,
        "replications": results,
    }


def _csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def export(report: dict, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "study.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    _csv(folder / "replications.csv", [
        {key: value for key, value in row.items() if key != "stations"}
        for row in report["replications"]
    ])
    _csv(folder / "stations.csv", [
        {"scenario": row["scenario"], "seed": row["seed"], **station}
        for row in report["replications"]
        for station in row["stations"]
    ])
