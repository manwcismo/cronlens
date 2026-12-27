import unittest
from datetime import datetime

from cronlens import CronError, next_runs, parse

# 2026-12-26 is a Saturday; 2026-12-28 is a Monday.


class TestNextRuns(unittest.TestCase):
    def test_daily(self):
        runs = next_runs("0 9 * * *", datetime(2026, 12, 26, 10, 0), 3)
        self.assertEqual(
            runs,
            [
                datetime(2026, 12, 27, 9, 0),
                datetime(2026, 12, 28, 9, 0),
                datetime(2026, 12, 29, 9, 0),
            ],
        )

    def test_strictly_after_start(self):
        # Starting exactly on a run time moves to the following run.
        runs = next_runs("0 9 * * *", datetime(2026, 12, 26, 9, 0), 1)
        self.assertEqual(runs, [datetime(2026, 12, 27, 9, 0)])
        # Seconds within the run minute also count as already passed.
        runs = next_runs("0 9 * * *", datetime(2026, 12, 26, 9, 0, 30), 1)
        self.assertEqual(runs, [datetime(2026, 12, 27, 9, 0)])

    def test_every_15_minutes(self):
        runs = next_runs("*/15 * * * *", datetime(2026, 12, 26, 10, 7), 3)
        self.assertEqual(
            runs,
            [
                datetime(2026, 12, 26, 10, 15),
                datetime(2026, 12, 26, 10, 30),
                datetime(2026, 12, 26, 10, 45),
            ],
        )

    def test_weekday_range_skips_weekend(self):
        runs = next_runs("30 9 * * 1-5", datetime(2026, 12, 26, 10, 0), 2)
        self.assertEqual(
            runs, [datetime(2026, 12, 28, 9, 30), datetime(2026, 12, 29, 9, 30)]
        )

    def test_hour_range_and_step(self):
        runs = next_runs("*/15 9-17 * * 1-5", datetime(2026, 12, 25, 17, 50), 3)
        # 2026-12-25 is a Friday; after 17:45 the next run is Monday 09:00.
        self.assertEqual(
            runs,
            [
                datetime(2026, 12, 28, 9, 0),
                datetime(2026, 12, 28, 9, 15),
                datetime(2026, 12, 28, 9, 30),
            ],
        )

    def test_dom_dow_or_semantics(self):
        # Both day-of-month (15th) and day-of-week (Monday) restricted:
        # classic cron fires when EITHER matches.
        runs = next_runs("0 9 15 * 1", datetime(2026, 12, 26, 10, 0), 5)
        self.assertEqual(
            runs,
            [
                datetime(2026, 12, 28, 9, 0),   # Monday
                datetime(2027, 1, 4, 9, 0),     # Monday
                datetime(2027, 1, 11, 9, 0),    # Monday
                datetime(2027, 1, 15, 9, 0),    # 15th (a Friday)
                datetime(2027, 1, 18, 9, 0),    # Monday
            ],
        )

    def test_only_dom_restricted(self):
        runs = next_runs("0 9 15 * *", datetime(2026, 12, 26, 10, 0), 2)
        self.assertEqual(
            runs, [datetime(2027, 1, 15, 9, 0), datetime(2027, 2, 15, 9, 0)]
        )

    def test_only_dow_restricted(self):
        runs = next_runs("0 9 * * 6", datetime(2026, 12, 26, 10, 0), 2)
        # Saturdays: today 09:00 already passed, so next week.
        self.assertEqual(
            runs, [datetime(2027, 1, 2, 9, 0), datetime(2027, 1, 9, 9, 0)]
        )

    def test_sunday_zero_and_seven_agree(self):
        start = datetime(2026, 12, 26, 10, 0)
        self.assertEqual(
            next_runs("0 9 * * 0", start, 2), next_runs("0 9 * * 7", start, 2)
        )
        self.assertEqual(
            next_runs("0 9 * * SUN", start, 1), [datetime(2026, 12, 27, 9, 0)]
        )

    def test_month_end_skips_short_months(self):
        runs = next_runs("0 0 31 * *", datetime(2026, 1, 30), 3)
        self.assertEqual(
            runs,
            [
                datetime(2026, 1, 31),
                datetime(2026, 3, 31),   # no Feb 31
                datetime(2026, 5, 31),   # no Apr 31
            ],
        )

    def test_leap_day(self):
        runs = next_runs("0 0 29 2 *", datetime(2025, 1, 1), 1)
        self.assertEqual(runs, [datetime(2028, 2, 29)])
        runs = next_runs("0 0 29 2 *", datetime(2024, 2, 29), 1)
        self.assertEqual(runs, [datetime(2028, 2, 29)])

    def test_many_leap_days_span_beyond_search_horizon(self):
        # The 10-year horizon applies per gap, so requesting several
        # leap days (spanning >10 years in total) still works.
        runs = next_runs("0 0 29 2 *", datetime(2025, 1, 1), 3)
        self.assertEqual(
            runs,
            [datetime(2028, 2, 29), datetime(2032, 2, 29), datetime(2036, 2, 29)],
        )

    def test_year_rollover(self):
        runs = next_runs("0 0 1 1 *", datetime(2026, 12, 26), 2)
        self.assertEqual(runs, [datetime(2027, 1, 1), datetime(2028, 1, 1)])

    def test_aliases(self):
        start = datetime(2026, 12, 26, 10, 0)
        self.assertEqual(
            next_runs("@daily", start, 1), [datetime(2026, 12, 27, 0, 0)]
        )
        self.assertEqual(
            next_runs("@hourly", start, 1), [datetime(2026, 12, 26, 11, 0)]
        )
        self.assertEqual(
            next_runs("@weekly", start, 1), [datetime(2026, 12, 27, 0, 0)]
        )
        self.assertEqual(
            next_runs("@monthly", start, 1), [datetime(2027, 1, 1, 0, 0)]
        )
        self.assertEqual(
            next_runs("@yearly", start, 1), [datetime(2027, 1, 1, 0, 0)]
        )

    def test_month_names(self):
        runs = next_runs("0 0 1 JAN *", datetime(2026, 12, 26), 1)
        self.assertEqual(runs, [datetime(2027, 1, 1)])

    def test_impossible_expression(self):
        with self.assertRaises(CronError):
            next_runs("0 0 30 2 *", datetime(2026, 1, 1), 1)

    def test_matches(self):
        expr = parse("30 9 * * 1-5")
        self.assertTrue(expr.matches(datetime(2026, 12, 28, 9, 30)))   # Monday
        self.assertFalse(expr.matches(datetime(2026, 12, 26, 9, 30)))  # Saturday
        self.assertFalse(expr.matches(datetime(2026, 12, 28, 9, 31)))

    def test_default_count_is_five(self):
        self.assertEqual(
            len(next_runs("0 9 * * *", datetime(2026, 12, 26))), 5
        )

    def test_beyond_max_date_is_cron_error(self):
        with self.assertRaises(CronError):
            next_runs("0 0 * * *", datetime(9999, 12, 31, 23, 59), 1)

    def test_bad_count(self):
        with self.assertRaises(CronError):
            next_runs("0 9 * * *", datetime(2026, 12, 26), 0)
        with self.assertRaises(CronError):
            next_runs("0 9 * * *", datetime(2026, 12, 26), "3")


if __name__ == "__main__":
    unittest.main()
