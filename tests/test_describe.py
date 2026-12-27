import unittest

from cronlens import CronError, describe


class TestDescribeZh(unittest.TestCase):
    def test_every_minute(self):
        self.assertEqual(describe("* * * * *", "zh"), "每分钟")

    def test_every_n_minutes(self):
        self.assertEqual(describe("*/15 * * * *", "zh"), "每 15 分钟")

    def test_daily_time(self):
        self.assertEqual(describe("0 9 * * *", "zh"), "每天 09:00")

    def test_weekday_range(self):
        self.assertEqual(describe("30 9 * * 1-5", "zh"), "每周一至周五 09:30")
        self.assertEqual(describe("30 9 * * MON-FRI", "zh"), "每周一至周五 09:30")

    def test_single_weekday(self):
        self.assertEqual(describe("0 9 * * 1", "zh"), "每周一 09:00")
        self.assertEqual(describe("0 9 * * 0", "zh"), "每周日 09:00")

    def test_weekday_list(self):
        self.assertEqual(describe("0 9 * * 1,3,5", "zh"), "每周一、周三、周五 09:00")

    def test_monthly(self):
        self.assertEqual(describe("0 0 1 * *", "zh"), "每月 1 日 00:00")
        self.assertEqual(describe("0 0 1,15 * *", "zh"), "每月 1 日、15 日 00:00")

    def test_yearly(self):
        self.assertEqual(describe("0 0 1 1 *", "zh"), "每年 1 月 1 日 00:00")

    def test_hourly_at_minute(self):
        self.assertEqual(describe("30 * * * *", "zh"), "每小时的第 30 分钟")
        self.assertEqual(describe("@hourly", "zh"), "每小时的第 0 分钟")

    def test_every_n_hours(self):
        self.assertEqual(describe("0 */6 * * *", "zh"), "每 6 小时（在第 0 分钟）")

    def test_step_within_hour_range(self):
        self.assertEqual(
            describe("*/15 9-17 * * 1-5", "zh"),
            "每周一至周五 09:00–17:59，每 15 分钟",
        )

    def test_multiple_times_a_day(self):
        self.assertEqual(
            describe("0 9,12,18 * * *", "zh"), "每天 09:00、12:00、18:00"
        )

    def test_aliases(self):
        self.assertEqual(describe("@daily", "zh"), "每天 00:00")
        self.assertEqual(describe("@weekly", "zh"), "每周日 00:00")
        self.assertEqual(describe("@monthly", "zh"), "每月 1 日 00:00")
        self.assertEqual(describe("@yearly", "zh"), "每年 1 月 1 日 00:00")

    def test_dom_dow_or_is_explicit(self):
        text = describe("0 9 15 * 1", "zh")
        self.assertIn("15 日", text)
        self.assertIn("周一", text)
        self.assertIn("满足其一", text)

    def test_truncated_step_is_not_every_n(self):
        # 0-30/15 fires at :00/:15/:30 only — not "every 15 minutes".
        text = describe("0-30/15 * * * *", "zh")
        self.assertNotIn("每 15 分钟", text)
        self.assertIn("30", text)
        # 0-12/6 hours fires at 00/06/12 only.
        self.assertEqual(
            describe("0 0-12/6 * * *", "zh"),
            "每天 00:00、06:00、12:00",
        )

    def test_complex_combination_is_readable(self):
        text = describe("5,10,15,20,25 1,2,3,4,5,6 * * *", "zh")
        self.assertTrue(text)
        self.assertIn("分钟", text)


class TestDescribeEn(unittest.TestCase):
    def test_every_minute(self):
        self.assertEqual(describe("* * * * *", "en"), "Every minute")

    def test_every_n_minutes(self):
        self.assertEqual(describe("*/15 * * * *", "en"), "Every 15 minutes")

    def test_daily_time(self):
        self.assertEqual(describe("0 9 * * *", "en"), "Every day at 09:00")

    def test_weekday_range(self):
        self.assertEqual(
            describe("30 9 * * 1-5", "en"),
            "Every Monday through Friday at 09:30",
        )

    def test_monthly_and_yearly(self):
        self.assertEqual(
            describe("0 0 1 * *", "en"), "On day 1 of every month at 00:00"
        )
        self.assertEqual(
            describe("0 0 1 1 *", "en"), "On day 1 of January at 00:00"
        )

    def test_step_within_hour_range(self):
        self.assertEqual(
            describe("*/15 9-17 * * 1-5", "en"),
            "Every 15 minutes, 09:00–17:59, every Monday through Friday",
        )

    def test_truncated_step_is_not_every_n(self):
        text = describe("0-30/15 * * * *", "en")
        self.assertNotIn("every 15 minutes", text.lower())

    def test_bad_language(self):
        with self.assertRaises(CronError):
            describe("* * * * *", "fr")


if __name__ == "__main__":
    unittest.main()
