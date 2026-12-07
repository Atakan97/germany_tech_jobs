import unittest
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from unittest.mock import Mock, patch

import config
from platforms.careerjet import CareerjetError, CareerjetFetcher


class TestCareerjet(unittest.TestCase):
    def setUp(self):
        settings = patch.multiple(config, CAREERJET_API_KEY="test-api-key",
            CAREERJET_REFERER="https://publisher.example/jobs", CAREERJET_USER_IP="8.8.8.8",
            SEARCH_QUERIES=["python"], MAX_PAGES_PER_QUERY=2)
        settings.start()
        self.addCleanup(settings.stop)
        self.fetcher = CareerjetFetcher()
        self.fetcher.enabled = True

    def job(self, days_old=0):
        published = datetime.now(timezone.utc)-timedelta(days=days_old, hours=1)
        return {"title":"Python Developer", "company":"Example", "locations":"Berlin",
                "date":format_datetime(published, usegmt=True), "url":"https://example.com/job",
                "description":"Python is required."}

    @patch("platforms.careerjet.requests.get")
    def test_v4_uses_basic_auth_and_normalizes_rfc_publication_dates(self, get):
        get.return_value = Mock(status_code=200)
        get.return_value.json.return_value = {"type":"JOBS", "jobs":[self.job()], "pages":1}
        jobs = self.fetcher.fetch()
        self.assertEqual(len(jobs), 1)
        self.assertTrue(jobs[0].published_at.endswith("+00:00"))
        args = get.call_args.kwargs
        self.assertEqual(get.call_args.args[0], "https://search.api.careerjet.net/v4/query")
        self.assertEqual(args["auth"], ("test-api-key", ""))
        self.assertEqual(args["headers"]["Referer"], config.CAREERJET_REFERER)
        self.assertEqual(args["params"]["sort"], "date")
        self.assertEqual(args["params"]["page_size"], config.CAREERJET_PAGESIZE)
        self.assertNotIn("affiliateid", args["params"])

    @patch("platforms.careerjet.requests.get")
    def test_old_rfc_postings_are_excluded(self, get):
        get.return_value = Mock(status_code=200)
        get.return_value.json.return_value = {"type":"JOBS", "jobs":[self.job(8)], "pages":1}
        self.assertEqual(self.fetcher.fetch(), [])

    @patch("platforms.careerjet.requests.get")
    def test_auth_error_is_not_a_successful_empty_result(self, get):
        get.return_value = Mock(status_code=403)
        with self.assertRaisesRegex(CareerjetError, "HTTP 403"):
            self.fetcher.fetch()

    @patch("platforms.careerjet.requests.get")
    def test_wrong_response_type_is_an_explicit_error(self, get):
        get.return_value = Mock(status_code=200)
        get.return_value.json.return_value = {"type":"LOCATIONS", "locations":[]}
        with self.assertRaisesRegex(CareerjetError, "JOBS response"):
            self.fetcher.fetch()

    @patch("platforms.careerjet.requests.get")
    def test_missing_registered_website_or_private_ip_stops_before_http(self, get):
        with patch.object(config, "CAREERJET_REFERER", ""):
            with self.assertRaisesRegex(CareerjetError, "CAREERJET_REFERER"):
                self.fetcher.fetch()
        with patch.object(config, "CAREERJET_USER_IP", "127.0.0.1"):
            with self.assertRaisesRegex(CareerjetError, "public IP"):
                self.fetcher.fetch()
        get.assert_not_called()
