#!/usr/bin/env python
"""Print the CK-NEXUS live development window (small terminal panel).

Usage::

    python scripts/ck-live-window.py            # refresh every 2 seconds
    python scripts/ck-live-window.py --once     # print once and exit
    python scripts/ck-live-window.py --interval 1 --events 10 --width 80

This only reads the shared feed file; it never posts events.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from creator_app.ai_team.live_room import get_live_window  # noqa: E402


def _positive(value: str) -> float:
    try:
        parsed = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a number") from exc
    if parsed < 0.5:
        raise argparse.ArgumentTypeError("must be at least 0.5 seconds")
    return parsed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="print one window and exit")
    parser.add_argument("--interval", type=_positive, default=2.0, help="refresh seconds")
    parser.add_argument("--events", type=int, default=8, help="recent events shown")
    parser.add_argument("--width", type=int, default=72, help="window width")
    args = parser.parse_args(argv)

    window = get_live_window()
    try:
        while True:
            if not args.once:
                print("\033[H\033[J", end="")
            print(window.render(width=args.width, events=args.events), flush=True)
            if args.once:
                return 0
            time.sleep(args.interval)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
