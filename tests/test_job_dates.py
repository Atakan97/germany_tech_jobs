import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from services.job_dates import parse_publication_date, published_within_days


class TestJobDates(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 10, 22, 12, tzinfo=timezone.utc)

    def test_supported_formats_share_the_same_utc_time(self):
        values = ["Thu, 22 Oct 2026 12:00:00 GMT", "2026-10-22T14:00:00+02:00",
                  "2026-10-22T12:00:00Z", "2026-10-22T12:00:00", self.now.timestamp(),
                  Decimal(str(self.now.timestamp())), str(int(self.now.timestamp()))]
        for value in values:
            with self.subTest(value=value):
                self.assertEqual(parse_publication_date(value), self.now)

    def test_old_careerjet_rfc_date_is_rejected(self):
        self.assertFalse(published_within_days("Wed, 05 Aug 2026 22:32:43 GMT", now=self.now))

    def test_periods_use_exact_hours_instead_of_rounded_days(self):
        for days in (1, 3, 7):
            boundary = self.now - timedelta(days=days)
            with self.subTest(days=days):
                self.assertTrue(published_within_days(boundary, days, self.now))
                self.assertFalse(published_within_days(boundary-timedelta(microseconds=1), days, self.now))

    def test_future_and_undated_postings_do_not_meet_a_period(self):
        for value in (None, "", self.now + timedelta(seconds=1)):
            with self.subTest(value=value):
                self.assertFalse(published_within_days(value, now=self.now))

    def test_invalid_dates_and_periods_are_explicit_errors(self):
        with self.assertRaises(ValueError):
            published_within_days("not a date", now=self.now)
        with self.assertRaises(ValueError):
            published_within_days(self.now, days=2, now=self.now)
        with self.assertRaises(ValueError):
            parse_publication_date(True)
