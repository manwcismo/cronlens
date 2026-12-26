"""cronlens — parse, explain and predict cron expressions.

Zero third-party dependencies; Python 3.10+ standard library only.

Example:
    >>> from datetime import datetime
    >>> from cronlens import parse, describe, next_runs
    >>> describe("30 9 * * 1-5", "zh")
    '每周一至周五 09:30'
    >>> next_runs("0 9 * * *", datetime(2026, 12, 26, 10, 0), 1)
    [datetime.datetime(2026, 12, 27, 9, 0)]
"""

from .core import ALIASES, CronError, CronExpression, describe, next_runs, parse

__version__ = "0.1.0"

__all__ = [
    "ALIASES",
    "CronError",
    "CronExpression",
    "describe",
    "next_runs",
    "parse",
    "__version__",
]
