"""Nightly refresh.

    python -m app.jobs.refresh --core
    python -m app.jobs.refresh --all
    python -m app.jobs.refresh --symbols AAPL,NESN.SW,7203.T
    python -m app.jobs.refresh --quotes
    python -m app.jobs.refresh --recompute
"""

from __future__ import annotations

import argparse
import json
import logging

from app.config import settings
from app.database import init_db
from app.services.refresh import recompute_all, refresh_all, refresh_core, refresh_symbols


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(description="Refresh cached ValueLens market data")
    parser.add_argument("--all", action="store_true", help="Every seeded company, plus benchmarks")
    parser.add_argument("--core", action="store_true", help="The starter set used on first deploy")
    parser.add_argument("--symbols", default="", help="Comma-separated Yahoo symbols to add or refresh")
    parser.add_argument("--quotes", action="store_true", help="Update quotes and recompute, keep stored statements")
    parser.add_argument("--recompute", action="store_true", help="Recompute valuations from cached statements")
    parser.add_argument("--edgar", action="store_true", help="Extend US filings with SEC EDGAR")
    parser.add_argument("--limit", type=int, default=0, help="Only the first N symbols of the chosen set")
    args = parser.parse_args(argv)
    init_db()
    if args.recompute:
        print(json.dumps({"recomputed": recompute_all()}))
        return
    edgar = args.edgar or settings.use_edgar
    if args.symbols:
        symbols = [part.strip() for part in args.symbols.split(",") if part.strip()]
        if args.limit:
            symbols = symbols[: args.limit]
        result = refresh_symbols(symbols, use_edgar=edgar, quotes_only=args.quotes)
    elif args.all:
        result = refresh_all(use_edgar=edgar, quotes_only=args.quotes)
    else:
        result = refresh_core(use_edgar=edgar, quotes_only=args.quotes)
    print(json.dumps({"ok": len(result["ok"]), "failed": result["failed"], "prices": result["prices"]}, indent=2))


if __name__ == "__main__":
    main()
