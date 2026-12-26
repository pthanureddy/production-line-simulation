"""SimPy processes, finite buffers and observation-window measurements."""

from dataclasses import dataclass
from random import Random
from statistics import mean

import simpy

from .config import Scenario, Study

STATION_STATES = ("starved", "processing", "blocked")


@dataclass(frozen=True)
class Part:
    sequence: int
    released_at: float


class TimeIntegral:
    """Integrate a piecewise constant value over the specified observation window."""

    def __init__(self, start: float, stop: float, value: float = 0):
        self.start, self.stop = start, stop
        self.value, self.last, self.area = value, 0.0, 0.0

    def set(self, now: float, value: float) -> None:
        overlap = max(0, min(now, self.stop) - max(self.last, self.start))
        self.area += self.value * overlap
        self.value = value
        self.last = now

    def average(self) -> float:
        self.set(self.stop, self.value)
        return self.area / (self.stop - self.start)


class Machine:
    def __init__(self, study: Study):
        self.states = {
            state: TimeIntegral(study.warmup, study.horizon, float(state == "starved"))
            for state in STATION_STATES
        }

    def set_state(self, now: float, active: str) -> None:
        for state, integral in self.states.items():
            integral.set(now, float(state == active))


def run_line(study: Study, scenario: Scenario, seed: int) -> dict:
    env = simpy.Environment()
    buffers = [simpy.Store(env, capacity=station.buffer) for station in scenario.stations]
    machines = [[Machine(study) for _ in range(station.machines)] for station in scenario.stations]
    wip = TimeIntegral(study.warmup, study.horizon)
    attempted = admitted = completed = 0
    cycle_times = []

    def release_parts():
        nonlocal attempted, admitted
        sequence = 0
        while True:
            attempted += 1
            if len(buffers[0].items) < buffers[0].capacity:
                admitted += 1
                wip.set(env.now, admitted - completed)
                yield buffers[0].put(Part(sequence, env.now))
            sequence += 1
            yield env.timeout(max(0.0, sequence * study.arrival_interval - env.now))

    def operate(index: int, machine: Machine):
        nonlocal completed
        station = scenario.stations[index]
        low, mode, high = station.service_minutes
        while True:
            machine.set_state(env.now, "starved")
            part = yield buffers[index].get()
            machine.set_state(env.now, "processing")
            # The same demand sequence and station receive the same quantile in every variant.
            draw = Random(f"{seed}:{index}:{part.sequence}")
            yield env.timeout(draw.triangular(low, high, mode))
            if index + 1 < len(buffers):
                machine.set_state(env.now, "blocked")
                yield buffers[index + 1].put(part)
            else:
                completed += 1
                wip.set(env.now, admitted - completed)
                if env.now >= study.warmup:
                    cycle_times.append(env.now - part.released_at)

    env.process(release_parts())
    for index, pool in enumerate(machines):
        for machine in pool:
            env.process(operate(index, machine))

    if study.warmup:
        env.run(until=study.warmup)
    initial_attempted, initial_admitted, initial_completed = attempted, admitted, completed
    env.run(until=study.horizon)
    window_attempted = attempted - initial_attempted
    window_admitted = admitted - initial_admitted
    window_completed = completed - initial_completed
    duration = study.horizon - study.warmup
    return {
        "scenario": scenario.name,
        "seed": seed,
        "attempted_releases": window_attempted,
        "admitted_releases": window_admitted,
        "missed_releases": window_attempted - window_admitted,
        "completed_parts": window_completed,
        "throughput_per_hour": window_completed * 60 / duration,
        "mean_cycle_minutes": mean(cycle_times) if cycle_times else None,
        "mean_wip": wip.average(),
        "initial_wip": initial_admitted - initial_completed,
        "final_wip": admitted - completed,
        "stations": [
            {
                "station": station.name,
                "machines": station.machines,
                "input_buffer_capacity": station.buffer,
                "nominal_capacity_per_hour": 60 * station.machines / mean(station.service_minutes),
                **{f"{state}_fraction": mean(machine.states[state].average() for machine in pool)
                   for state in STATION_STATES},
            }
            for station, pool in zip(scenario.stations, machines, strict=True)
        ],
    }
