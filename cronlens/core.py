"""Core parsing, description and next-run calculation for cronlens.

Standard 5-field cron: minute hour day-of-month month day-of-week.

Supported syntax per field:
    *            every value
    */n          every n-th value
    a            a single value
    a-b          an inclusive range
    a-b/n        a range with a step
    a/n          shorthand for a-max/n
    x,y,z        a comma-separated list of any of the above

Month names JAN-DEC and weekday names SUN-SAT are accepted
(case-insensitive) in their respective fields.  Weekday 0 and 7 both
mean Sunday.  Aliases: @hourly, @daily, @midnight, @weekly, @monthly,
@yearly, @annually.

Day matching follows the classic cron rule: when both day-of-month and
day-of-week are restricted (i.e. neither covers its full range), a day
matches when *either* field matches (OR semantics).  When only one is
restricted, that one decides.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

__all__ = [
    "CronError",
    "CronExpression",
    "parse",
    "describe",
    "next_runs",
    "ALIASES",
]


class CronError(ValueError):
    """Raised when a cron expression is invalid or never matches."""


ALIASES = {
    "@hourly": "0 * * * *",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@weekly": "0 0 * * 0",
    "@monthly": "0 0 1 * *",
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
}

_MONTH_NAMES = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12,
}
_WEEKDAY_NAMES = {
    "SUN": 0, "MON": 1, "TUE": 2, "WED": 3, "THU": 4, "FRI": 5, "SAT": 6,
}

# (field name, minimum, maximum, name table or None)
_FIELD_SPECS = (
    ("minute", 0, 59, None),
    ("hour", 0, 23, None),
    ("day-of-month", 1, 31, None),
    ("month", 1, 12, _MONTH_NAMES),
    ("day-of-week", 0, 7, _WEEKDAY_NAMES),
)

# How far ahead next_runs() searches before giving up.  Ten years covers
# the longest possible gap for a real schedule (Feb 29 across a non-leap
# century year, e.g. 2096 -> 2104) while still terminating quickly for
# impossible expressions such as "0 0 30 2 *".
_SEARCH_YEARS = 10


def _short(text: str, limit: int = 60) -> str:
    """Truncate user input echoed in error messages."""
    return text if len(text) <= limit else text[:limit] + "…"


def _parse_field(text: str, spec) -> frozenset:
    name, lo, hi, names = spec
    original = text

    if names:
        def _sub(match: re.Match) -> str:
            key = match.group(0).upper()
            if key not in names:
                raise CronError(
                    f"invalid {name} field {_short(original)!r}: "
                    f"unknown name {_short(key)!r}"
                )
            return str(names[key])

        text = re.sub(r"[A-Za-z]+", _sub, text)
    # Fields without a name table reject letters naturally in
    # _parse_item, with a message that points at the real problem
    # (e.g. a non-numeric step in "*/x").

    values: set[int] = set()
    for item in text.split(","):
        if not item:
            raise CronError(
                f"invalid {name} field {_short(original)!r}: "
                "empty item in list"
            )
        values.update(_parse_item(item, name, lo, hi, original))
    if not values:
        raise CronError(
            f"invalid {name} field {_short(original)!r}: no values"
        )
    return frozenset(values)


def _parse_item(item: str, name: str, lo: int, hi: int, field_text: str) -> set:
    def fail(reason: str) -> CronError:
        return CronError(
            f"invalid {name} field {_short(field_text)!r}: {reason}"
        )

    base, slash, step_text = item.partition("/")
    step = 1
    if slash:
        if not step_text.isdigit():
            raise fail(
                f"step {_short(step_text)!r} is not a positive integer"
            )
        # A step with thousands of digits is just "huge" (only the
        # first value matches); int() would raise past the digit limit.
        step = int(step_text) if len(step_text) <= 9 else 10**9
        if step == 0:
            raise fail("step must not be 0")

    if base == "*":
        start, end = lo, hi
    elif "-" in base:
        start_text, _, end_text = base.partition("-")
        if not (start_text.isdigit() and end_text.isdigit()):
            raise fail(f"malformed range {_short(base)!r}")
        if len(start_text) > 9 or len(end_text) > 9:
            raise fail(f"value in range {_short(base)!r} out of range {lo}-{hi}")
        start, end = int(start_text), int(end_text)
        if start > end:
            raise fail(
                f"range {_short(base)!r} starts after it ends "
                "(wrap-around ranges are not supported; use a list)"
            )
    elif base.isdigit():
        if len(base) > 9:
            raise fail(f"value out of range {lo}-{hi}")
        start = int(base)
        # "a/n" means a-max/n; a bare "a" is just the single value.
        end = hi if slash else start
    else:
        raise fail(f"malformed value {_short(item)!r}")

    for value in (start, end):
        if not lo <= value <= hi:
            raise fail(f"value {value} out of range {lo}-{hi}")

    return set(range(start, end + 1, step))


@dataclass(frozen=True)
class CronExpression:
    """A parsed cron expression."""

    expression: str  # as given by the user (alias preserved)
    fields: tuple  # the five raw field strings (alias expanded)
    minutes: frozenset
    hours: frozenset
    days_of_month: frozenset
    months: frozenset
    days_of_week: frozenset  # normalised: 0=Sunday .. 6=Saturday

    # -- matching -----------------------------------------------------
    @property
    def _dom_restricted(self) -> bool:
        return self.days_of_month != frozenset(range(1, 32))

    @property
    def _dow_restricted(self) -> bool:
        return self.days_of_week != frozenset(range(0, 7))

    def _day_matches(self, when: datetime) -> bool:
        dom_ok = when.day in self.days_of_month
        # Python: Monday=0..Sunday=6.  Cron: Sunday=0, Monday=1..Saturday=6.
        dow_ok = ((when.weekday() + 1) % 7) in self.days_of_week
        if self._dom_restricted and self._dow_restricted:
            return dom_ok or dow_ok
        if self._dom_restricted:
            return dom_ok
        if self._dow_restricted:
            return dow_ok
        return True

    def matches(self, when: datetime) -> bool:
        """Return True if the schedule fires in the minute containing *when*."""
        return (
            when.minute in self.minutes
            and when.hour in self.hours
            and when.month in self.months
            and self._day_matches(when)
        )

    # -- next runs ----------------------------------------------------
    def next_after(self, start: datetime) -> datetime:
        """The first run time strictly after *start*."""
        return self.next_runs(start, 1)[0]

    def next_runs(self, start: datetime, count: int = 5) -> list:
        """The next *count* run times strictly after *start*.

        The search jumps field by field (next month / day / hour /
        minute) instead of scanning minute by minute, so even a
        once-every-four-years schedule is found in a few thousand
        steps at most.
        """
        if not isinstance(count, int) or isinstance(count, bool) or count < 1:
            raise CronError("count must be at least 1")
        try:
            return self._next_runs_inner(start, count)
        except OverflowError:
            raise CronError(
                "no run time found before the maximum representable "
                f"date (start {start.isoformat()})"
            ) from None

    def _next_runs_inner(self, start: datetime, count: int) -> list:
        # First candidate: the start of the minute after `start`.
        candidate = start.replace(second=0, microsecond=0) + timedelta(minutes=1)
        deadline_year = start.year + _SEARCH_YEARS
        sorted_minutes = sorted(self.minutes)
        sorted_hours = sorted(self.hours)
        results: list[datetime] = []

        while len(results) < count:
            if candidate.year > deadline_year:
                raise CronError(
                    f"no run time found within {_SEARCH_YEARS} years after "
                    f"{start.isoformat()}; the expression may be impossible "
                    "(e.g. February 30)"
                )
            if candidate.month not in self.months:
                candidate = _first_of_next_month(candidate)
            elif not self._day_matches(candidate):
                candidate = (candidate + timedelta(days=1)).replace(
                    hour=0, minute=0
                )
            elif candidate.hour not in self.hours:
                later = [h for h in sorted_hours if h > candidate.hour]
                if later:
                    candidate = candidate.replace(hour=later[0], minute=0)
                else:
                    candidate = (candidate + timedelta(days=1)).replace(
                        hour=0, minute=0
                    )
            elif candidate.minute not in self.minutes:
                later = [m for m in sorted_minutes if m > candidate.minute]
                if later:
                    candidate = candidate.replace(minute=later[0])
                else:
                    candidate = (candidate + timedelta(hours=1)).replace(minute=0)
            else:
                results.append(candidate)
                candidate = candidate + timedelta(minutes=1)
                # The horizon applies per gap, not to the whole request:
                # asking for several leap days spans more than 10 years.
                deadline_year = candidate.year + _SEARCH_YEARS
        return results


def _first_of_next_month(when: datetime) -> datetime:
    if when.month == 12:
        return when.replace(year=when.year + 1, month=1, day=1, hour=0, minute=0)
    return when.replace(month=when.month + 1, day=1, hour=0, minute=0)


def parse(expression: str) -> CronExpression:
    """Parse *expression* into a :class:`CronExpression`.

    Raises :class:`CronError` with a clear message on invalid input.
    """
    if not isinstance(expression, str) or not expression.strip():
        raise CronError("empty cron expression")
    text = expression.strip()

    if text.startswith("@"):
        expanded = ALIASES.get(text.lower())
        if expanded is None:
            supported = ", ".join(sorted(ALIASES))
            raise CronError(
                f"unsupported alias {_short(text)!r}; "
                f"supported aliases: {supported}"
            )
        fields = tuple(expanded.split())
    else:
        fields = tuple(text.split())
        if len(fields) != 5:
            raise CronError(
                "expected 5 fields (minute hour day-of-month month "
                f"day-of-week), got {len(fields)}: {_short(expression)!r}"
            )

    parsed = [_parse_field(f, spec) for f, spec in zip(fields, _FIELD_SPECS)]
    minutes, hours, dom, months, dow = parsed
    # Normalise Sunday: 7 -> 0.
    dow = frozenset(0 if d == 7 else d for d in dow)
    return CronExpression(
        expression=text,
        fields=fields,
        minutes=minutes,
        hours=hours,
        days_of_month=dom,
        months=months,
        days_of_week=dow,
    )


def next_runs(expression, start: datetime, count: int = 5) -> list:
    """Convenience wrapper: parse (if needed) and compute next run times."""
    expr = expression if isinstance(expression, CronExpression) else parse(expression)
    return expr.next_runs(start, count)


# ----------------------------------------------------------------------
# Human-readable description (Chinese / English)
# ----------------------------------------------------------------------

_ZH_WEEKDAYS = ["日", "一", "二", "三", "四", "五", "六"]  # index 0=Sunday
_EN_WEEKDAYS = [
    "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday",
]
_EN_MONTHS = [
    "", "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


def _is_full(values: frozenset, lo: int, hi: int) -> bool:
    return values == frozenset(range(lo, hi + 1))


def _step_of(values: frozenset, lo: int, hi: int):
    """Return n if values is the full ``lo, lo+n, ...`` ladder to *hi*.

    A truncated ladder such as ``0-30/15`` minutes ({0, 15, 30}) is
    NOT "every 15 minutes" — :45 is missing — so the ladder must
    reach the end of the field range.
    """
    ordered = sorted(values)
    if len(ordered) < 2 or ordered[0] != lo:
        return None
    step = ordered[1] - ordered[0]
    if step <= 1:
        return None
    if ordered[-1] + step <= hi:
        return None  # truncated: another rung would still fit
    if ordered == list(range(lo, ordered[-1] + 1, step)):
        return step
    return None


def _is_range(values: frozenset) -> bool:
    ordered = sorted(values)
    return len(ordered) > 1 and ordered == list(range(ordered[0], ordered[-1] + 1))


def _join_zh(parts) -> str:
    return "、".join(parts)


def _join_en(parts) -> str:
    if len(parts) == 1:
        return parts[0]
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def _weekday_phrase(dow: frozenset, lang: str) -> str:
    """e.g. 周一至周五 / Monday through Friday / 周一、周三、周五."""
    ordered = sorted(dow)
    # Present Sunday last when it appears in a list with other days,
    # except for a contiguous range that starts at Sunday (0-5 etc.).
    if lang == "zh":
        if _is_range(dow) and len(ordered) > 1:
            return f"周{_ZH_WEEKDAYS[ordered[0]]}至周{_ZH_WEEKDAYS[ordered[-1]]}"
        display = [d for d in ordered if d != 0] + ([0] if 0 in dow else [])
        return _join_zh([f"周{_ZH_WEEKDAYS[d]}" for d in display])
    if _is_range(dow) and len(ordered) > 1:
        return f"{_EN_WEEKDAYS[ordered[0]]} through {_EN_WEEKDAYS[ordered[-1]]}"
    display = [d for d in ordered if d != 0] + ([0] if 0 in dow else [])
    return _join_en([_EN_WEEKDAYS[d] for d in display])


def _month_phrase(months: frozenset, lang: str) -> str:
    ordered = sorted(months)
    if lang == "zh":
        if _is_range(months) and len(ordered) > 1:
            return f"{ordered[0]}–{ordered[-1]} 月"
        return _join_zh([f"{m} 月" for m in ordered])
    if _is_range(months) and len(ordered) > 1:
        return f"{_EN_MONTHS[ordered[0]]} through {_EN_MONTHS[ordered[-1]]}"
    return _join_en([_EN_MONTHS[m] for m in ordered])


def _dom_phrase(dom: frozenset, lang: str) -> str:
    ordered = sorted(dom)
    if lang == "zh":
        if _is_range(dom) and len(ordered) > 1:
            return f"{ordered[0]}–{ordered[-1]} 日"
        return _join_zh([f"{d} 日" for d in ordered])
    if _is_range(dom) and len(ordered) > 1:
        return f"day {ordered[0]}–{ordered[-1]}"
    return "day " + _join_en([str(d) for d in ordered])


def _date_phrase(expr: CronExpression, lang: str) -> str:
    """Describe the day/month part, e.g. 每天 / 每周一至周五 / 每月 1 日."""
    dom_full = _is_full(expr.days_of_month, 1, 31)
    dow_full = _is_full(expr.days_of_week, 0, 6)
    month_full = _is_full(expr.months, 1, 12)
    zh = lang == "zh"

    if dom_full and dow_full and month_full:
        return "每天" if zh else "every day"

    if not dom_full and not dow_full:
        # OR semantics: make it explicit.
        dom = _dom_phrase(expr.days_of_month, lang)
        dow = _weekday_phrase(expr.days_of_week, lang)
        if zh:
            base = f"每月 {dom}或每{dow}（满足其一即可）"
            if not month_full:
                base = f"每年 {_month_phrase(expr.months, lang)}的{base}"
            return base
        base = f"on {dom} of the month or on {dow} (either one matches)"
        if not month_full:
            base += f", in {_month_phrase(expr.months, lang)}"
        return base

    if not dow_full:
        dow = _weekday_phrase(expr.days_of_week, lang)
        if zh:
            if month_full:
                return f"每{dow}"
            return f"每年 {_month_phrase(expr.months, lang)}的每{dow}"
        if month_full:
            return f"every {dow}"
        return f"every {dow} in {_month_phrase(expr.months, lang)}"

    if not dom_full:
        dom = _dom_phrase(expr.days_of_month, lang)
        if zh:
            if month_full:
                return f"每月 {dom}"
            return f"每年 {_month_phrase(expr.months, lang)} {dom}"
        if month_full:
            return f"on {dom} of every month"
        return f"on {dom} of {_month_phrase(expr.months, lang)}"

    # Only the month is restricted.
    months = _month_phrase(expr.months, lang)
    return f"每年 {months}每天" if zh else f"every day in {months}"


def describe(expression, lang: str = "zh") -> str:
    """Translate a cron expression into a human-readable sentence.

    *lang* is ``"zh"`` (Chinese) or ``"en"`` (English).
    """
    if lang not in ("zh", "en"):
        raise CronError(f"unsupported language {lang!r}; use 'zh' or 'en'")
    expr = expression if isinstance(expression, CronExpression) else parse(expression)
    zh = lang == "zh"
    date = _date_phrase(expr, lang)
    date_is_daily = _is_full(expr.days_of_month, 1, 31) and _is_full(
        expr.days_of_week, 0, 6
    ) and _is_full(expr.months, 1, 12)

    minutes, hours = expr.minutes, expr.hours
    minute_full = _is_full(minutes, 0, 59)
    hour_full = _is_full(hours, 0, 23)
    minute_step = _step_of(minutes, 0, 59)
    hour_step = _step_of(hours, 0, 23)

    def cap(text: str) -> str:
        return text if zh else text[0].upper() + text[1:]

    # Every minute / every N minutes, all day.
    if hour_full and (minute_full or minute_step):
        if minute_full:
            core = "每分钟" if zh else "every minute"
        else:
            core = f"每 {minute_step} 分钟" if zh else f"every {minute_step} minutes"
        if date_is_daily:
            return cap(core)
        return cap(f"{date}，{core}" if zh else f"{core}, {date}")

    # Every N hours at a fixed minute.
    if len(minutes) == 1 and hour_step:
        minute = next(iter(minutes))
        if zh:
            core = f"每 {hour_step} 小时（在第 {minute} 分钟）"
            return cap(core if date_is_daily else f"{date}，{core}")
        core = f"every {hour_step} hours at minute {minute}"
        return cap(core if date_is_daily else f"{core}, {date}")

    # Fixed minute, every hour.
    if len(minutes) == 1 and hour_full:
        minute = next(iter(minutes))
        if zh:
            core = f"每小时的第 {minute} 分钟"
            return cap(core if date_is_daily else f"{date}，{core}")
        core = f"at minute {minute} of every hour"
        return cap(core if date_is_daily else f"{core}, {date}")

    # Step/list minutes within an hour range or single hour.
    if not hour_full and (minute_step or minute_full):
        ordered_hours = sorted(hours)
        if minute_full:
            freq_zh, freq_en = "每分钟", "every minute"
        else:
            freq_zh = f"每 {minute_step} 分钟"
            freq_en = f"every {minute_step} minutes"
        if _is_range(hours):
            span_zh = f"{ordered_hours[0]:02d}:00–{ordered_hours[-1]:02d}:59"
            span_en = span_zh
        elif len(hours) == 1:
            span_zh = span_en = f"{ordered_hours[0]:02d}:00–{ordered_hours[0]:02d}:59"
        else:
            span_zh = _join_zh([f"{h} 点" for h in ordered_hours])
            span_en = _join_en([f"{h:02d}:xx" for h in ordered_hours])
        if zh:
            return cap(f"{date} {span_zh}，{freq_zh}")
        return cap(f"{freq_en}, {span_en}, {date}")

    # Concrete clock times (small cross product of hours x minutes).
    if len(hours) * len(minutes) <= 12:
        times = [
            f"{h:02d}:{m:02d}"
            for h in sorted(hours)
            for m in sorted(minutes)
        ]
        if zh:
            return cap(f"{date} {_join_zh(times)}")
        return cap(f"{date} at {_join_en(times)}")

    # Fallback: readable field-by-field拼接 for complex combinations.
    def field_desc(values, lo, hi, unit_zh, unit_en):
        ordered = sorted(values)
        step = _step_of(values, lo, hi)
        if _is_full(values, lo, hi):
            return f"每{unit_zh}" if zh else f"every {unit_en}"
        if step:
            return f"每 {step} {unit_zh}" if zh else f"every {step} {unit_en}s"
        if _is_range(values):
            if zh:
                return f"{unit_zh} {ordered[0]}–{ordered[-1]}"
            return f"{unit_en} {ordered[0]}–{ordered[-1]}"
        listed = _join_zh([str(v) for v in ordered]) if zh else _join_en(
            [str(v) for v in ordered]
        )
        return f"{unit_zh}为 {listed}" if zh else f"{unit_en} {listed}"

    minute_desc = field_desc(minutes, 0, 59, "分钟", "minute")
    hour_desc = field_desc(hours, 0, 23, "小时", "hour")
    if zh:
        return cap(f"{date}，{hour_desc}，{minute_desc}时运行")
    return cap(f"Runs {date}, {hour_desc}, {minute_desc}")
