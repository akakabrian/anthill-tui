#!/usr/bin/env python3
"""SimAnt TUI entry point."""

from __future__ import annotations

import argparse
import sys


def main() -> None:
    parser = argparse.ArgumentParser(description="SimAnt TUI — ant colony simulator")
    parser.add_argument("--seed", type=int, default=None,
                        help="Random seed for reproducible worlds")
    args = parser.parse_args()

    from anthill_tui.app import SimAntApp
    app = SimAntApp(seed=args.seed)
    try:
        app.run()
    finally:
        # Reset terminal mouse tracking on exit
        sys.stdout.write(
            "\033[?1000l\033[?1002l\033[?1003l\033[?1006l\033[?1015l\033[?25h"
        )
        sys.stdout.flush()


if __name__ == "__main__":
    main()
