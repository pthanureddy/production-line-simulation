# Production Line Simulation

This study uses discrete-event simulation (DES) to examine a capacity decision. Does a serial manufacturing line benefit more from extra buffer space ahead of assembly or an additional workstation? The model uses synthetic inputs and is suitable for reproducing and reviewing the method.

## Model and assumptions

Material moves through machining, washing, assembly and inspection. Stations have FIFO input buffers of finite capacity and independent parallel machines where configured. A machine keeps its finished part until downstream space is available. The source offers one part every 3.5 minutes, discarding a release opportunity when the first buffer is full. Service times are triangular with explicit minimum, mode and maximum. Use the same value for all three to model a fixed task time.

The model runs on a continuous calendar for 2,400 minutes. It omits the first 480 minutes from reported results. Parts already in the system at the warm-up boundary carry into the measurement window. SimPy processes simultaneous events in a stable scheduler order. A source release and a buffer opening at the same timestamp can therefore depend on event order.

Each replication uses the same service-time quantile at the same station for the same demand sequence number across scenarios. This pairing lets the comparisons reuse equivalent random inputs even after an alternative changes congestion or the order parts are served. Independent seed values distinguish replications.

## Run

Use Python 3.11 or later. From the repository root, create a virtual environment with `python -m venv .venv` and activate it with `.venv\Scripts\Activate.ps1` on Windows or `source .venv/bin/activate` on Linux and macOS.

```sh
python -m pip install ".[test]"
python -m pytest
production-line-study scenarios/assembly_line.json --replications 24 --seed 4200 --output results
```

The command writes `results/study.json` with inputs, scenario summaries and individual runs, `results/replications.csv` with replication-level metrics and `results/stations.csv` with machine-state and capacity diagnostics per station. The JSON includes a 95% percentile bootstrap interval for each scenario's paired difference in mean throughput. Intervals describe variation under the model's inputs. Their accuracy depends on the number of replications, and they do not measure uncertainty in any real factory.

## Read the output

- **Throughput** counts parts completed in the observation window per simulated hour.
- **Cycle time** measures time from admission to exit for parts completed in that window, including parts admitted before warm-up ended. Across replications the report averages each run's mean equally. Parts still in the system at the end are excluded.
- **Work in process (WIP)** is the time-weighted count of admitted parts in machines and buffers. Initial and final WIP also appear in each run.
- **Machine states** split scheduled time into processing, waiting for input, and waiting for downstream buffer space. Nominal capacity is based on mean service time and machine count. Use those values alongside the throughput response to distinguish a bottleneck from an upstream station that spends time blocked.
- **Missed releases** count incoming opportunities rejected at the first buffer. The source does not retry them or carry them as backlog.

## Results for the included configuration

These means use 24 paired replications per scenario with seeds 4200–4223. Each replication measures 32 hours after the warm-up. Cycle times are minutes per completed part and WIP is in parts.

| Scenario | Parts/hour | Cycle time | Mean WIP | Paired throughput change and 95% bootstrap interval |
| --- | ---: | ---: | ---: | --- |
| Baseline | 12.00 | 67.25 | 13.45 | Reference |
| Assembly input buffer of 8 instead of 2 | 12.03 | 97.05 | 19.45 | +0.03 [0.01, 0.04] parts/hour |
| Second assembly machine | 15.01 | 70.21 | 17.56 | +3.01 [2.98, 3.04] parts/hour |
| Second assembly machine and second inspection machine | 17.15 | 16.00 | 4.57 | +5.14 [5.12, 5.16] parts/hour |

The larger buffer adds about 30 minutes of cycle time for very little extra throughput. The second assembly machine shifts the constraint to inspection, whose nominal capacity is 15 parts/hour. Adding inspection capacity brings throughput close to the offered rate of 17.14 parts/hour. Throughput can be slightly above the rounded offered rate over a finite window because it counts completions from incoming WIP. Compare the machine-state fractions in `stations.csv` to see how upstream blocking recedes after both capacity changes.

## Implementation and verification

| Module | Purpose |
| --- | --- |
| `config.py` | Validates inputs and applies station overrides while preserving routing order |
| `model.py` | Schedules releases and machine processes in SimPy and measures the observation window |
| `experiments.py` | Runs matched seed pairs, calculates comparisons and writes JSON and CSV |
| `cli.py` | Runs a configured study and reports validation or file errors |

Tests check a hand-calculated tandem line, blocking, event boundaries, WIP and material conservation, machine-time accounting, deterministic replay and report exports. GitHub Actions builds the wheel, installs it, runs pytest and publishes the generated reports for both Python 3.11 and 3.12.

## Limits of the study

This model uses one product family, fixed routing, continuous availability, instantaneous transfers and synthetic cycle-time distributions. To use the method with an industrial partner, gather timestamped part movements, shift calendars, reliability data and staffing constraints. Compare baseline throughput, cycle time and WIP with observed production data, review model assumptions with operators, and validate the model before recommending an investment. This study was developed with AI assistance as portfolio work.
