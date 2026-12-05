"""CLI for synthetic data generation."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from fulfilliq.ingestion.generator import generate_synthetic_data


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic FulfillIQ data")
    parser.add_argument("--seed", type=int, default=20261204)
    parser.add_argument("--out-dir", type=Path, default=Path("data"))
    parser.add_argument("--days", type=int, default=14)
    args = parser.parse_args()
    result = generate_synthetic_data(args.seed, args.out_dir, days=args.days)
    print(
        json.dumps(
            {
                "seed": result.seed,
                "tables": {k: str(v) for k, v in result.tables.items()},
                "content_hashes": result.content_hashes,
                "fault_windows": result.fault_windows,
                "notice": "Synthetic data only.",
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
