import unittest
from datetime import datetime, timezone, timedelta
from services.text_utils import (
    clean_text,
    make_dedupe_key,
    make_job_id,
    remote_guess,
    build_job,
)
from services.job_dates import published_within_days


class TestTextUtils(unittest.TestCase):

    def test_clean_text_removes_html_and_scripts(self):
        html_input = "<div><script>alert(1)</script><h1>Junior Developer</h1> &amp; Engineer</div>"
        cleaned = clean_text(html_input)
        self.assertEqual(cleaned, "Junior Developer & Engineer")

    def test_clean_text_none_value(self):
        self.assertEqual(clean_text(None), "")

    def test_make_dedupe_key_consistency(self):
        key1 = make_dedupe_key("Software Engineer", "Google", "Berlin")
        key2 = make_dedupe_key("Software Engineer ", " Google", "berlin ")
        self.assertEqual(key1, key2)
        self.assertEqual(len(key1), 20)

    def test_make_job_id_with_url(self):
        url = "https://example.com/jobs/123"
        job_id = make_job_id("Adzuna", url, "Dev", "Company")
        self.assertTrue(job_id.startswith("adzuna:"))
        self.assertEqual(len(job_id.split(":")[1]), 20)

    def test_remote_guess_positive(self):
        self.assertTrue(remote_guess("This is a 100% remote job", "Berlin"))
        self.assertTrue(remote_guess("Backend role", "Home Office, Germany"))
        self.assertTrue(remote_guess("Fullstack WFH developer", ""))

    def test_remote_guess_negative(self):
        self.assertFalse(remote_guess("On-site office role in city center", "Berlin, Germany"))

    def test_published_within_days(self):
        now_str = datetime.now(timezone.utc).isoformat()
        old_str = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()

        self.assertTrue(published_within_days(now_str, days=3))
        self.assertFalse(published_within_days(old_str, days=3))
        self.assertFalse(published_within_days(None, days=3))

    def test_build_job(self):
        job = build_job(
            source="TestPlatform",
            query="python",
            title="<b>Python Developer</b>",
            company="Acme Corp",
            location="Berlin",
            remote=False,
            job_link="https://test.com/job/1",
            published_at="2026-08-15T00:00:00Z",
            description="Looking for a junior Python engineer to work remote.",
        )
        self.assertEqual(job.title, "Python Developer")
        self.assertEqual(job.source, "TestPlatform")
        self.assertTrue(job.remote_guess)
        self.assertEqual(job.job_id, make_job_id("TestPlatform", "https://test.com/job/1", "Python Developer", "Acme Corp"))

    def test_build_job_keeps_description_paragraphs_and_list_items(self):
        job = build_job(
            source="TestPlatform", query="python", title="<b>Python Developer</b>",
            company="Example", location="Berlin", remote=False,
            job_link="https://example.com/job/1", published_at=None,
            description="<h2>Requirements</h2><ul><li>Python is required.</li>"
                        "<li>React or Vue is a plus.</li></ul><p>We build R&amp;D tools.</p>",
        )
        self.assertEqual(job.description,
                         "Requirements\nPython is required.\nReact or Vue is a plus.\nWe build R&D tools.")
        self.assertEqual(job.title, "Python Developer")


if __name__ == "__main__":
    unittest.main()
