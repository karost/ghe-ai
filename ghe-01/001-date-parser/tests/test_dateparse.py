import datetime
import unittest

from dateparse import parse_date


class ParseDateTest(unittest.TestCase):
    def test_valid(self):
        for text, ymd in [("2026-12-29", (2026, 12, 29)), ("2026-01-01", (2026, 1, 1))]:
            self.assertEqual(parse_date(text), datetime.date(*ymd))

    def test_leap_years(self):
        self.assertEqual(parse_date("2024-02-29"), datetime.date(2024, 2, 29))
        self.assertEqual(parse_date("2000-02-29"), datetime.date(2000, 2, 29))

    def test_dates_that_do_not_exist(self):
        for text in ["1900-02-29", "2026-02-29", "2026-04-31", "2026-13-01",
                     "2026-00-10", "2026-01-00"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_date(text)

    def test_wrong_format(self):
        for text in ["", "2026-1-5", "20260105", "29-12-2026", " 2026-01-05",
                     "2026-01-05\n", "2026/01/05", "๒๐๒๖-๐๑-๐๕", "abc"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_date(text)
