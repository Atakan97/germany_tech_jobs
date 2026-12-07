from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

from services.job_maintenance import maintain_jobs
from tests.api_helpers import DynamoDBTestCase


class TestJobMaintenance(DynamoDBTestCase):
    def set_publication_date(self, key, value):
        self.repository.table.update_item(Key={"dedupe_key": key}, UpdateExpression="SET published_at = :date",
                                          ExpressionAttributeValues={":date": value})

    def test_cleanup_deletes_only_older_records_and_dry_run_preserves_them(self):
        now = datetime.now(timezone.utc)
        for key, days in (("old", 8), ("boundary", 7), ("recent", 1)):
            self.save_job(key)
            self.set_publication_date(key, (now-timedelta(days=days)).isoformat())
        preview = self.repository.delete_expired_jobs(dry_run=True, now=now)
        self.assertEqual(preview["expired"], 1)
        self.assertEqual(preview["deleted"], 0)
        self.assertIsNotNone(self.repository.get_job("old"))
        result = self.repository.delete_expired_jobs(now=now)
        self.assertEqual(result["deleted"], 1)
        self.assertIsNone(self.repository.get_job("old"))
        self.assertIsNotNone(self.repository.get_job("boundary"))
        self.assertIsNotNone(self.repository.get_job("recent"))

    def test_refreshed_posting_is_not_deleted_from_an_old_scan(self):
        self.save_job()
        self.set_publication_date("first", (datetime.now(timezone.utc)-timedelta(days=8)).isoformat())
        real_delete = self.repository.table.delete_item

        def refresh_before_delete(**arguments):
            self.set_publication_date("first", datetime.now(timezone.utc).isoformat())
            return real_delete(**arguments)

        with patch.object(self.repository.table, "delete_item", side_effect=refresh_before_delete):
            result = self.repository.delete_expired_jobs()
        self.assertEqual(result["changed"], 1)
        self.assertEqual(result["deleted"], 0)
        self.assertIsNotNone(self.repository.get_job("first"))

    def test_bad_legacy_date_stops_cleanup_before_any_delete(self):
        self.save_job("old")
        self.set_publication_date("old", (datetime.now(timezone.utc)-timedelta(days=8)).isoformat())
        self.save_job("broken")
        self.set_publication_date("broken", "not a date")
        with self.assertRaises(ValueError):
            self.repository.delete_expired_jobs()
        self.assertIsNotNone(self.repository.get_job("old"))

    def test_storage_rejects_expired_and_undated_inputs(self):
        job = self.save_job()
        job.dedupe_key = "expired"
        job.published_at = (datetime.now(timezone.utc)-timedelta(days=8)).isoformat()
        result = self.repository.save_jobs([job])
        self.assertEqual(result["outside_retention"], 1)
        self.assertIsNone(self.repository.get_job("expired"))
        job.published_at = None
        self.assertEqual(self.repository.save_jobs([job])["saved"], 0)

    def test_due_link_check_is_persisted_and_not_repeated_before_its_interval(self):
        self.save_job()
        now = datetime.now(timezone.utc)
        checker = Mock()
        checker.check.return_value = {"url":"https://example.com/jobs/first", "status":"unavailable",
            "http_status":404, "checked_at":now.isoformat(), "next_check_at":int((now+timedelta(hours=6)).timestamp())}
        first = maintain_jobs(self.repository, checker=checker, now=now)
        second = maintain_jobs(self.repository, checker=checker, now=now+timedelta(minutes=10))
        self.assertEqual(first["unavailable"], 1)
        self.assertEqual(second["checked"], 0)
        checker.check.assert_called_once()
        self.assertEqual(self.repository.get_job("first")["source_link_check"]["http_status"], 404)

    def test_link_write_does_not_recreate_deleted_jobs_or_overwrite_new_urls(self):
        self.save_job()
        original = self.repository.get_job("first")
        self.repository.table.update_item(Key={"dedupe_key":"first"}, UpdateExpression="SET job_link = :url",
                                          ExpressionAttributeValues={":url":"https://example.com/new"})
        self.assertFalse(self.repository.save_source_link_check(original, {"status":"unavailable"}))
        self.repository.table.delete_item(Key={"dedupe_key":"first"})
        self.assertFalse(self.repository.save_source_link_check(original, {"status":"unavailable"}))
        self.assertIsNone(self.repository.get_job("first"))
