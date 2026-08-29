#!/usr/bin/env python3
"""CLI to predict Tawuniya/MedGulf per-life rates for a new tender, and,
optionally, Bupa's win probability at a candidate rate.

Examples
--------
    python scripts/predict_cli.py \\
        --lives 4500 --region Central --type Corporate \\
        --direct-or-broker Broker --client-status Renewal \\
        --current-insurer Tawuniya --broker-group "Aon Saudi LLC" \\
        --inception-year 2026 --inception-month 3 --days-of-coverage 365

    # add --bupa-rate to also get a win-probability estimate
    python scripts/predict_cli.py --lives 4500 --region Central --type Corporate \\
        --direct-or-broker Broker --client-status Renewal --current-insurer Tawuniya \\
        --broker-group Direct --inception-year 2026 --inception-month 3 \\
        --days-of-coverage 365 --bupa-rate 9500
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.pricing.predict import predict_rate, win_probability


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--lives", type=int, required=True)
    p.add_argument("--region", required=True, help="Central/Western/Eastern/Southern/Northern")
    p.add_argument("--type", required=True, help="Corporate/SME")
    p.add_argument("--direct-or-broker", required=True, help="Direct/Broker")
    p.add_argument("--client-status", required=True, help="New/Renewal")
    p.add_argument("--current-insurer", required=True, help="Bupa/Tawuniya/MedGulf/New/Takaful")
    p.add_argument("--broker-group", default="Direct", help="Broker name, or 'Direct'/'Unknown'")
    p.add_argument("--inception-year", type=int, required=True)
    p.add_argument("--inception-month", type=int, required=True)
    p.add_argument("--days-of-coverage", type=int, default=365)
    p.add_argument("--bupa-rate", type=float, default=None, help="Optional: your candidate per-life rate")
    args = p.parse_args()

    tender = dict(
        lives=args.lives,
        region=args.region,
        type=args.type,
        direct_or_broker=args.direct_or_broker,
        client_status=args.client_status,
        current_insurer=args.current_insurer,
        broker_group=args.broker_group,
        inception_year=args.inception_year,
        inception_month=args.inception_month,
        days_of_coverage=args.days_of_coverage,
    )

    result = {c: predict_rate(tender, c) for c in ("tawuniya", "medgulf")}
    if args.bupa_rate is not None:
        result["win_probability"] = win_probability(tender, args.bupa_rate)

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
