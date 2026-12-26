"""Command-line entry point for a configured capacity study."""

import argparse
import logging
from pathlib import Path

from .config import load_study
from .experiments import compare, export


def main() -> None:
    parser = argparse.ArgumentParser(description="Run paired production-line capacity experiments.")
    parser.add_argument("config", type=Path, help="JSON study configuration")
    parser.add_argument("--replications", type=int, default=24)
    parser.add_argument("--seed", type=int, default=4200, help="First replication seed")
    parser.add_argument("--output", type=Path, default=Path("results"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        study = load_study(args.config)
        logging.info("Running %s scenarios with %s paired replications", len(study.scenarios), args.replications)
        report = compare(study, args.replications, args.seed)
        export(report, args.output)
    except (OSError, ValueError) as error:
        parser.exit(2, f"Cannot run study: {error}\n")
    for row in report["summaries"]:
        logging.info(
            "%-21s %6.2f parts/hour (%+.2f versus baseline)",
            row["scenario"],
            row["mean_throughput_per_hour"],
            row["paired_throughput_delta_per_hour"],
        )
    logging.info("Wrote JSON and CSV reports to %s", args.output)


if __name__ == "__main__":
    main()
