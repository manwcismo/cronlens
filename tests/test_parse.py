import unittest

from cronlens import CronError, parse


class TestParse(unittest.TestCase):
    def test_wildcards(self):
        expr = parse("* * * * *")
        self.assertEqual(expr.minutes, frozenset(range(60)))
        self.assertEqual(expr.hours, frozenset(range(24)))
        self.assertEqual(expr.days_of_month, frozenset(range(1, 32)))
        self.assertEqual(expr.months, frozenset(range(1, 13)))
        self.assertEqual(expr.days_of_week, frozenset(range(7)))

    def test_single_values(self):
        expr = parse("30 9 15 6 3")
        self.assertEqual(expr.minutes, frozenset({30}))
        self.assertEqual(expr.hours, frozenset({9}))
        self.assertEqual(expr.days_of_month, frozenset({15}))
        self.assertEqual(expr.months, frozenset({6}))
        self.assertEqual(expr.days_of_week, frozenset({3}))

    def test_step(self):
        self.assertEqual(parse("*/15 * * * *").minutes, frozenset({0, 15, 30, 45}))
        self.assertEqual(parse("0 */6 * * *").hours, frozenset({0, 6, 12, 18}))

    def test_range(self):
        self.assertEqual(parse("0 9-17 * * *").hours, frozenset(range(9, 18)))

    def test_range_with_step(self):
        self.assertEqual(
            parse("0-30/10 * * * *").minutes, frozenset({0, 10, 20, 30})
        )

    def test_list(self):
        self.assertEqual(
            parse("0,15,30,45 * * * *").minutes, frozenset({0, 15, 30, 45})
        )
        self.assertEqual(parse("0 9,12,18 * * *").hours, frozenset({9, 12, 18}))

    def test_mixed_list(self):
        self.assertEqual(
            parse("0,10-20/5,50 * * * *").minutes,
            frozenset({0, 10, 15, 20, 50}),
        )

    def test_value_with_step(self):
        # "5/20" is shorthand for "5-59/20".
        self.assertEqual(parse("5/20 * * * *").minutes, frozenset({5, 25, 45}))

    def test_month_names(self):
        self.assertEqual(parse("0 0 1 JAN *").months, frozenset({1}))
        self.assertEqual(parse("0 0 1 jan-mar *").months, frozenset({1, 2, 3}))
        self.assertEqual(parse("0 0 1 Jun,Dec *").months, frozenset({6, 12}))

    def test_weekday_names(self):
        self.assertEqual(parse("0 9 * * MON").days_of_week, frozenset({1}))
        self.assertEqual(
            parse("0 9 * * mon-fri").days_of_week, frozenset({1, 2, 3, 4, 5})
        )
        self.assertEqual(parse("0 9 * * Sun,Sat").days_of_week, frozenset({0, 6}))

    def test_sunday_as_seven(self):
        self.assertEqual(parse("0 0 * * 7").days_of_week, frozenset({0}))
        self.assertEqual(parse("0 0 * * 5-7").days_of_week, frozenset({5, 6, 0}))

    def test_extra_whitespace(self):
        expr = parse("  30   9  *  *  1-5  ")
        self.assertEqual(expr.minutes, frozenset({30}))

    def test_aliases(self):
        self.assertEqual(parse("@hourly").fields, ("0", "*", "*", "*", "*"))
        self.assertEqual(parse("@daily").fields, ("0", "0", "*", "*", "*"))
        self.assertEqual(parse("@midnight").fields, ("0", "0", "*", "*", "*"))
        self.assertEqual(parse("@weekly").fields, ("0", "0", "*", "*", "0"))
        self.assertEqual(parse("@monthly").fields, ("0", "0", "1", "*", "*"))
        self.assertEqual(parse("@yearly").fields, ("0", "0", "1", "1", "*"))
        self.assertEqual(parse("@annually").fields, ("0", "0", "1", "1", "*"))
        self.assertEqual(parse("@DAILY").fields, ("0", "0", "*", "*", "*"))


class TestParseErrors(unittest.TestCase):
    def assert_invalid(self, expression, fragment=None):
        with self.assertRaises(CronError) as ctx:
            parse(expression)
        if fragment:
            self.assertIn(fragment, str(ctx.exception))

    def test_empty(self):
        self.assert_invalid("")
        self.assert_invalid("   ")

    def test_wrong_field_count(self):
        self.assert_invalid("* * * *", "5 fields")
        self.assert_invalid("* * * * * *", "5 fields")
        self.assert_invalid("0 9 * * 1 extra", "5 fields")

    def test_out_of_range(self):
        self.assert_invalid("60 * * * *", "minute")
        self.assert_invalid("* 24 * * *", "hour")
        self.assert_invalid("* * 0 * *", "day-of-month")
        self.assert_invalid("* * 32 * *", "day-of-month")
        self.assert_invalid("* * * 13 *", "month")
        self.assert_invalid("* * * * 8", "day-of-week")

    def test_bad_step(self):
        self.assert_invalid("*/0 * * * *", "step")
        self.assert_invalid("*/x * * * *", "step")
        self.assert_invalid("*/-1 * * * *")

    def test_bad_range(self):
        self.assert_invalid("50-10 * * * *", "range")
        self.assert_invalid("0 9 * * FRI-MON", "range")
        self.assert_invalid("a-b * * * *")

    def test_bad_list(self):
        self.assert_invalid("1,,2 * * * *")
        self.assert_invalid(",1 * * * *")
        self.assert_invalid("1, * * * *")

    def test_unknown_names(self):
        self.assert_invalid("0 0 1 FOO *", "month")
        self.assert_invalid("0 0 * * XYZ", "day-of-week")
        self.assert_invalid("JAN * * * *", "minute")
        self.assert_invalid("0 0 * MON *", "month")

    def test_unsupported_alias(self):
        self.assert_invalid("@reboot", "alias")
        self.assert_invalid("@every", "alias")

    def test_huge_numbers_are_cron_errors_not_value_errors(self):
        # Thousands of digits must not trip Python's int digit limit.
        self.assert_invalid("9" * 5000 + " * * * *", "out of range")
        self.assert_invalid("0-" + "9" * 5000 + " * * * *", "out of range")
        # A huge step is valid and means "only the first value".
        expr = parse("*/" + "9" * 5000 + " * * * *")
        self.assertEqual(expr.minutes, frozenset({0}))

    def test_garbage(self):
        self.assert_invalid("hello world")
        self.assert_invalid("0 9 * * 1#2")
        self.assert_invalid("0 9 L * *")


if __name__ == "__main__":
    unittest.main()
