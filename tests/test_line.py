from dataclasses import replace
from pathlib import Path

import pytest

from production_line.config import Scenario, Station, Study, load_study
from production_line.model import TimeIntegral, run_line

CONFIG = Path(__file__).resolve().parents[1] / "scenarios" / "assembly_line.json"


def station(name, duration, buffer=1):
    return Station(name, 1, buffer, (duration, duration, duration))


def test_hand_calculated_tandem_line():
    # Releases at 0, 4 and 8 complete at 3, 7 and 11. The last is outside [0, 10).
    baseline = Scenario("baseline", (station("cut", 2), station("inspect", 1)))
    row = run_line(Study(10, 0, 4, (baseline,)), baseline, seed=1)
    assert row["completed_parts"] == 2
    assert row["mean_cycle_minutes"] == 3
    assert row["mean_wip"] == pytest.approx(0.8)
    assert row["final_wip"] == 1
    assert row["stations"][0]["processing_fraction"] == pytest.approx(0.6)


def test_full_buffer_blocks_upstream_and_misses_release_opportunities():
    baseline = Scenario("baseline", (station("cut", 1), station("inspect", 5)))
    row = run_line(Study(20, 0, 1, (baseline,)), baseline, seed=1)
    assert row["completed_parts"] == 3
    assert row["missed_releases"] > 0
    assert row["stations"][0]["blocked_fraction"] > 0
    assert row["stations"][1]["processing_fraction"] == pytest.approx(0.95)


def test_warmup_carry_in_and_exclusion_of_final_timestamp():
    baseline = Scenario("baseline", (station("cut", 1),))
    row = run_line(Study(4, 2, 1, (baseline,)), baseline, seed=1)
    assert row["initial_wip"] == row["final_wip"] == 1
    assert row["completed_parts"] == row["admitted_releases"] == 2
    assert row["mean_wip"] == 1


def test_empty_completion_window_is_reported_as_missing():
    baseline = Scenario("baseline", (station("cut", 100),))
    row = run_line(Study(2, 0, 1, (baseline,)), baseline, seed=1)
    assert row["throughput_per_hour"] == 0
    assert row["mean_cycle_minutes"] is None


def test_time_integration_clips_both_ends():
    gauge = TimeIntegral(5, 10)
    gauge.set(2, 2)
    gauge.set(8, 3)
    gauge.set(20, 0)
    assert gauge.average() == pytest.approx(2.4)


@pytest.mark.parametrize("seed", [15, 16, 17])
def test_conservation_and_machine_accounting(seed):
    study = load_study(CONFIG)
    for scenario in study.scenarios:
        row = run_line(study, scenario, seed)
        assert row["initial_wip"] + row["admitted_releases"] - row["completed_parts"] == row["final_wip"]
        assert row["attempted_releases"] == row["admitted_releases"] + row["missed_releases"]
        assert row["mean_wip"] <= sum(item.buffer + item.machines for item in scenario.stations)
        for item in row["stations"]:
            fractions = [item[state] for state in ("starved_fraction", "blocked_fraction", "processing_fraction")]
            assert sum(fractions) == pytest.approx(1)
            assert all(0 <= value <= 1 for value in fractions)


def test_seeded_replay_and_distinct_replications():
    study = load_study(CONFIG)
    baseline = study.scenarios[0]
    assert run_line(study, baseline, 15) == run_line(study, baseline, 15)
    assert run_line(study, baseline, 15)["mean_cycle_minutes"] != run_line(study, baseline, 16)["mean_cycle_minutes"]


def test_more_assembly_capacity_improves_throughput_on_synthetic_line():
    study = load_study(CONFIG)
    baseline = study.scenarios[0]
    parallel = replace(baseline, stations=(
        *baseline.stations[:2], replace(baseline.stations[2], machines=2), baseline.stations[3]
    ))
    assert run_line(study, parallel, 16)["throughput_per_hour"] > run_line(study, baseline, 16)["throughput_per_hour"]
