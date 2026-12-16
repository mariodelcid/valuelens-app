"""Add listings that are not in the starter universe.

One symbol per line. Blank lines and lines starting with # are ignored.

    python -m app.seed.expand path/to/symbols.txt
"""

from __future__ import annotations

import sys

from app.jobs.refresh import main


def main_expand(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        raise SystemExit("Usage: python -m app.seed.expand symbols.txt")
    symbols: list[str] = []
    with open(args[0], encoding="utf-8") as handle:
        for line in handle:
            text = line.split("#", 1)[0].strip().upper()
            if text:
                symbols.append(text)
    if not symbols:
        raise SystemExit("No symbols in that file.")
    main(["--symbols", ",".join(symbols)])


if __name__ == "__main__":
    main_expand()
