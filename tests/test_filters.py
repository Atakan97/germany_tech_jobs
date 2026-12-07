import unittest
from datetime import datetime, timezone
from services.filter_service import (
    is_senior_title,
    passes_focus,
    filter_job_records,
)
from services.text_utils import build_job

class TestFilterService(unittest.TestCase):

    def test_is_senior_title_positive(self):
        self.assertTrue(is_senior_title("Senior Python Developer"))
        self.assertTrue(is_senior_title("Sr. Software Engineer"))
        self.assertTrue(is_senior_title("Lead Fullstack Developer"))
        self.assertTrue(is_senior_title("Head of Engineering"))
        self.assertTrue(is_senior_title("Engineering Manager"))
        self.assertTrue(is_senior_title("Software Architect"))
        self.assertTrue(is_senior_title("Software-Architekt / Leading Engineer (m/w/d)"))
        self.assertTrue(is_senior_title("Teamleiter Softwareentwicklung"))
        self.assertTrue(is_senior_title("Leitender Entwickler"))

    def test_is_senior_title_negative(self):
        self.assertFalse(is_senior_title("Junior Software Engineer"))
        self.assertFalse(is_senior_title("Graduate Python Developer"))
        self.assertFalse(is_senior_title("Fullstack Developer"))
        self.assertFalse(is_senior_title(None))

    def test_passes_focus(self):
        self.assertTrue(passes_focus("Java Developer", "Writing Spring Boot code"))
        self.assertFalse(passes_focus("Accountant", "Handling financial reports"))

    def test_filter_job_records_pipeline(self):
        published = datetime.now(timezone.utc).isoformat()
        jobs = [
            build_job("Adzuna", "python", "Junior Python Developer", "TechCo", "Berlin", False, "http://1", published, "Python, Docker, English"),
            build_job("Adzuna", "python", "Senior Lead Architect", "TechCo", "Berlin", False, "http://2", published, "Python"),
            build_job("Adzuna", "python", "Software-Architekt / Leading Engineer (m/w/d)", "TechCo", "Berlin", False, "http://3", published, "Python"),
            build_job("Adzuna", "python", "Junior Developer", "TechCo", "Berlin", False, "http://4", published, "Deutschkenntnisse erforderlich (C1)"),
            build_job("Adzuna", "python", "Sales Manager", "TechCo", "Berlin", False, "http://5", published, "Sales and marketing"),
            build_job("Jooble", "python", "Junior Python Developer", "TechCo", "Berlin", False, "http://6", published, "Python, Docker, English"),
        ]

        filtered = filter_job_records(jobs)
        self.assertEqual(len(filtered), 2)
        titles = [j.title for j in filtered]
        self.assertIn("Junior Python Developer", titles)
        self.assertIn("Junior Developer", titles)


if __name__ == "__main__":
    unittest.main()
