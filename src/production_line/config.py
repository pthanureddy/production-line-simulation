"""Load and validate the study design before scheduling simulation events."""

from dataclasses import dataclass, replace
import json
from math import isfinite
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Station:
    name: str
    machines: int
    buffer: int
    service_minutes: tuple[float, float, float]


@dataclass(frozen=True)
class Scenario:
    name: str
    stations: tuple[Station, ...]


@dataclass(frozen=True)
class Study:
    horizon: float
    warmup: float
    arrival_interval: float
    scenarios: tuple[Scenario, ...]


def _fields(value: Any, *, required: set[str], optional: set[str] = frozenset()) -> None:
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    if required - value.keys() or value.keys() - required - optional:
        raise ValueError(f"Expected required fields {sorted(required)} and optional fields {sorted(optional)}")


def _number(value: Any, label: str, *, allow_zero: bool = False) -> float:
    if type(value) not in (int, float) or not isfinite(value) or value < 0 or (not value and not allow_zero):
        raise ValueError(f"{label} must be a finite {'nonnegative' if allow_zero else 'positive'} number")
    return float(value)


def _positive_int(value: Any, label: str) -> int:
    if type(value) is not int or value < 1:
        raise ValueError(f"{label} must be a positive integer")
    return value


def _name(value: Any) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError("Names must be nonempty strings without surrounding whitespace")
    return value


def _service(value: Any) -> tuple[float, float, float]:
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError("service_minutes must contain [minimum, mode, maximum]")
    low, mode, high = (_number(point, "service_minutes") for point in value)
    if not low <= mode <= high:
        raise ValueError("service_minutes must be ordered minimum <= mode <= maximum")
    return low, mode, high


def _station(value: dict) -> Station:
    _fields(value, required={"name", "machines", "buffer", "service_minutes"})
    return Station(
        _name(value["name"]),
        _positive_int(value["machines"], "machines"),
        _positive_int(value["buffer"], "buffer"),
        _service(value["service_minutes"]),
    )


def _variant(value: dict, baseline: tuple[Station, ...]) -> Scenario:
    _fields(value, required={"name", "changes"})
    changes = value["changes"]
    if not isinstance(changes, dict) or not changes or changes.keys() - {station.name for station in baseline}:
        raise ValueError("changes must reference at least one station in the baseline")
    stations = []
    for station in baseline:
        change = changes.get(station.name, {})
        _fields(change, required=set(), optional={"machines", "buffer", "service_minutes"})
        stations.append(replace(
            station,
            machines=_positive_int(change.get("machines", station.machines), "machines"),
            buffer=_positive_int(change.get("buffer", station.buffer), "buffer"),
            service_minutes=_service(change["service_minutes"]) if "service_minutes" in change else station.service_minutes,
        ))
    if tuple(stations) == baseline:
        raise ValueError("A scenario must change at least one station parameter")
    return Scenario(_name(value["name"]), tuple(stations))


def load_study(path: Path) -> Study:
    data = json.loads(path.read_text(encoding="utf-8"))
    _fields(data, required={"horizon_minutes", "warmup_minutes", "arrival_interval_minutes", "stations", "variants"})
    horizon = _number(data["horizon_minutes"], "horizon_minutes")
    warmup = _number(data["warmup_minutes"], "warmup_minutes", allow_zero=True)
    interval = _number(data["arrival_interval_minutes"], "arrival_interval_minutes")
    if warmup >= horizon:
        raise ValueError("warmup_minutes must be less than horizon_minutes")
    if not isinstance(data["stations"], list) or not data["stations"]:
        raise ValueError("stations must be a nonempty array in routing order")
    stations = tuple(_station(item) for item in data["stations"])
    if len({station.name for station in stations}) != len(stations):
        raise ValueError("Station names must be unique")
    if not isinstance(data["variants"], list) or not data["variants"]:
        raise ValueError("variants must be a nonempty array of alternatives")
    scenarios = (Scenario("baseline", stations), *(_variant(item, stations) for item in data["variants"]))
    if len({scenario.name for scenario in scenarios}) != len(scenarios):
        raise ValueError("Scenario names must be unique, including the reserved name baseline")
    return Study(horizon, warmup, interval, scenarios)
