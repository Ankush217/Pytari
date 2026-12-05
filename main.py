#!/usr/bin/env python3
"""Command-line launcher for Pytari.

Examples:
    python main.py PM.a26
    python main.py RR.a26 --scale 4 --no-audio
    python main.py game.a26 --fullscreen
"""
from __future__ import annotations

import argparse
from collections.abc import Sequence


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="pytari",
        description="Run a headerless Atari 2600 ROM image with Pytari.",
    )
    parser.add_argument("rom", help="path to a raw .a26 ROM image (2 KiB - 256 KiB)")
    parser.add_argument(
        "--scale",
        type=int,
        default=4,
        metavar="N",
        help="integer pixel scale in windowed mode (default: 4 -> 640x768)",
    )
    parser.add_argument(
        "--fullscreen",
        action="store_true",
        help="start fullscreen (the picture is fitted to the display)",
    )
    parser.add_argument(
        "--no-audio",
        dest="audio",
        action="store_false",
        help="disable sound output",
    )
    parser.set_defaults(audio=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments and hand off to :func:`pytari.app.run`."""
    parser = build_parser()
    args = parser.parse_args(argv)

    # Import lazily so `python main.py --help` works without pygame installed.
    from pytari.app import run

    try:
        return run(
            args.rom,
            scale=args.scale,
            fullscreen=args.fullscreen,
            audio=args.audio,
        )
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    return 2  # parser.error() exits; this keeps type checkers happy


if __name__ == "__main__":
    raise SystemExit(main())
