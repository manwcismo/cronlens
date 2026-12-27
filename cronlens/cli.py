"""Command-line interface for cronlens."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime

from . import __version__
from .core import CronError, describe, parse

_ZH_WEEKDAYS = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"]
_EN_WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]


def _parse_from(text: str) -> datetime:
    # datetime.fromisoformat handles "Z" only from Python 3.11; normalise
    # it so the documented 3.10+ support holds.
    normalised = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
    try:
        return datetime.fromisoformat(normalised)
    except ValueError:
        raise CronError(
            f"invalid --from time {text!r}; expected ISO format, "
            "e.g. 2026-12-26T10:00:00"
        )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cronlens",
        description=(
            "Explain a cron expression in Chinese and English and show "
            "its next run times. / 把 cron 表达式翻译成人话并列出接下来"
            "的运行时间。"
        ),
    )
    parser.add_argument(
        "expression",
        help='cron expression, e.g. "*/15 9-17 * * 1-5" or "@daily"',
    )
    parser.add_argument(
        "--version", action="version", version=f"cronlens {__version__}"
    )
    parser.add_argument(
        "--next",
        type=int,
        default=5,
        metavar="N",
        help="how many upcoming run times to show (default: 5)",
    )
    parser.add_argument(
        "--lang",
        choices=("zh", "en", "both"),
        default="both",
        help="description language: zh, en, or both (default: both)",
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="only check validity; exit code 0 = valid, 1 = invalid",
    )
    parser.add_argument(
        "--from",
        dest="start",
        metavar="ISO",
        help="start time in ISO format, e.g. 2026-12-26T10:00:00 "
        "(default: now)",
    )
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)

    try:
        expr = parse(args.expression)
    except CronError as exc:
        if args.validate:
            print(f"invalid / 无效: {exc}")
        else:
            print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.validate:
        print(f"valid / 有效: {args.expression}")
        return 0

    if args.next < 1:
        print("error: --next must be at least 1", file=sys.stderr)
        return 2

    print(f"表达式 / Expression: {args.expression}")
    if args.lang in ("zh", "both"):
        print(f"中文: {describe(expr, 'zh')}")
    if args.lang in ("en", "both"):
        print(f"English: {describe(expr, 'en')}")

    try:
        start = _parse_from(args.start) if args.start else datetime.now()
        runs = expr.next_runs(start, args.next)
    except CronError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.lang == "en":
        print(f"Next {len(runs)} run(s) after {start:%Y-%m-%d %H:%M:%S}:")
    else:
        print(f"接下来 {len(runs)} 次运行（起点 {start:%Y-%m-%d %H:%M:%S}）:")
    for run in runs:
        cron_dow = (run.weekday() + 1) % 7
        if args.lang == "zh":
            weekday = _ZH_WEEKDAYS[cron_dow]
        elif args.lang == "en":
            weekday = _EN_WEEKDAYS[cron_dow]
        else:
            weekday = f"{_ZH_WEEKDAYS[cron_dow]} {_EN_WEEKDAYS[cron_dow]}"
        print(f"  {run:%Y-%m-%d %H:%M} ({weekday})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
