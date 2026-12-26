import csv
import json
from pathlib import Path

import pytest

from production_line.config import load_study
from production_line.experiments import compare, export

CONFIG = Path(__file__).resolve().parents[1] / "scenarios" / "assembly_line.json"


@pytest.mark.parametrize(
    ("target", "replacement", "error"),
    [
        ("horizon_minutes", 0, "positive number"),
        ("warmup_minutes", 2400, "less than horizon"),
        ("arrival_interval_minutes", True, "positive number"),
        ("arrival_interval_minutes", float("inf"), "finite"),
        ("stations", [], "nonempty"),
        ("stations", [{"name": "one", "machines": 1, "buffer": 0, "service_minutes": [1, 1, 1]}], "positive integer"),
        ("stations", [{"name": "one", "machines": 1, "buffer": 1, "service_minutes": [2, 1, 3]}], "ordered"),
        ("variants", [{"name": "invalid", "changes": {"other": {"buffer": 2}}}], "station in the baseline"),
        ("variants", [{"name": "invalid", "changes": {"assembly": {"buffer": 2}}}], "must change"),
        ("variants", [{"name": "baseline", "changes": {"assembly": {"buffer": 3}}}], "unique"),
    ],
)
def test_invalid_studies(target, replacement, error, tmp_path):
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    config[target] = replacement
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(ValueError, match=error):
        load_study(path)


def test_experiment_exports_seed_pairs_and_station_diagnostics(tmp_path):
    study = load_study(CONFIG)
    results = compare(study, 3, 101)
    assert results["seeds"] == [101, 102, 103]
    assert len(results["replications"]) == 12
    baseline, *alternatives = results["summaries"]
    assert baseline["paired_throughput_bootstrap_95_interval"] == [0, 0]
    assert alternatives[1]["paired_throughput_delta_per_hour"] > 0
    export(results, tmp_path)
    assert json.loads((tmp_path / "study.json").read_text(encoding="utf-8")) == results
    with (tmp_path / "stations.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 48
    assert {row["seed"] for row in rows if row["scenario"] == "parallel_assembly"} == {"101", "102", "103"}


def test_single_replication_is_rejected():
    with pytest.raises(ValueError, match="at least two"):
        compare(load_study(CONFIG), 1, 42)
