from __future__ import annotations

import argparse
from pathlib import Path

from .config import DEFAULT_CONFIG_PATH, DEFAULT_FUNDS_PATH, load_config, load_funds


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="SEC 13F holdings analyzer")
    parser.add_argument(
        "--config",
        default=str(DEFAULT_CONFIG_PATH),
        help="Path to settings JSON file.",
    )
    parser.add_argument(
        "--funds",
        default=str(DEFAULT_FUNDS_PATH),
        help="Path to funds text file.",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("fetch", help="Fetch individual fund 13F reports.")
    subparsers.add_parser("summarize", help="Generate cross-fund charts and Excel summary.")
    subparsers.add_parser("all", help="Fetch fund reports, then generate cross-fund summary.")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    config = load_config(Path(args.config))

    if args.command in {"fetch", "all"}:
        from .batch_analyzer import run_batch

        funds = load_funds(Path(args.funds))
        run_batch(config, funds)

    if args.command in {"summarize", "all"}:
        from .cross_fund_analysis import run_summary

        run_summary(config)


if __name__ == "__main__":
    main()
