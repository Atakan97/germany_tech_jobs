import socket
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, Mock, patch

import requests

from services.source_links import SourceLinkChecker


def response(status, location=None):
    result = MagicMock()
    result.__enter__.return_value = result
    result.status_code = status
    result.headers = {} if location is None else {"Location":location}
    return result


class TestSourceLinks(unittest.TestCase):
    def setUp(self):
        public_dns = patch("services.source_links.socket.getaddrinfo", return_value=[
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34",443))])
        public_dns.start()
        self.addCleanup(public_dns.stop)
        self.session = Mock()
        self.checker = SourceLinkChecker(self.session)
        self.now = datetime(2026,10,22,12,tzinfo=timezone.utc)

    def test_missing_links_are_distinct_from_temporary_errors(self):
        for http_status, expected in [(200,"available"),(404,"unavailable"),(410,"unavailable"),
                                      (403,"check_failed"),(429,"check_failed"),(503,"check_failed")]:
            with self.subTest(http_status=http_status):
                self.session.get.return_value = response(http_status)
                result = self.checker.check("https://example.com/job", self.now)
                self.assertEqual(result["status"], expected)
                self.assertEqual(result["http_status"], http_status)

    def test_redirect_destination_is_checked_without_reading_the_page_body(self):
        self.session.get.side_effect = [response(302,"https://jobs.example.com/role"), response(404)]
        result = self.checker.check("https://example.com/job", self.now)
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(self.session.get.call_count, 2)
        self.assertTrue(all(call.kwargs["stream"] for call in self.session.get.call_args_list))

    def test_network_failure_has_a_saved_retry_state(self):
        self.session.get.side_effect = requests.Timeout()
        result = self.checker.check("https://example.com/job", self.now)
        self.assertEqual(result["status"], "check_failed")
        self.assertEqual(result["error_type"], "Timeout")
        self.assertEqual(result["next_check_at"], int((self.now+timedelta(minutes=30)).timestamp()))

    def test_private_initial_and_redirect_addresses_are_not_requested(self):
        private = [(socket.AF_INET,socket.SOCK_STREAM,6,"",("169.254.169.254",80))]
        public = [(socket.AF_INET,socket.SOCK_STREAM,6,"",("93.184.216.34",443))]
        self.session.get.return_value = response(302,"http://169.254.169.254/latest/meta-data")
        with patch("services.source_links.socket.getaddrinfo", side_effect=[public,private]):
            result = self.checker.check("https://example.com/job", self.now)
        self.assertEqual(result["status"], "check_failed")
        self.session.get.assert_called_once()
        self.session.get.reset_mock()
        with patch("services.source_links.socket.getaddrinfo", return_value=private):
            self.assertEqual(self.checker.check("http://127.0.0.1/job")["status"], "check_failed")
        self.session.get.assert_not_called()

    def test_redirect_loops_and_credential_urls_are_rejected(self):
        self.session.get.return_value = response(302,"/same-link")
        self.assertEqual(self.checker.check("https://example.com/same-link")["status"], "check_failed")
        self.assertEqual(self.session.get.call_count, 6)
        self.session.get.reset_mock()
        self.assertEqual(self.checker.check("https://user:secret@example.com/job")["status"], "check_failed")
        self.session.get.assert_not_called()
