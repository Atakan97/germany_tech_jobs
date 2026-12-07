import importlib.util
import unittest

if importlib.util.find_spec("langgraph") is None:
    raise unittest.SkipTest("Install requirements-agent.txt to run the analyzer tests.")

from job_analysis.experience_fields import build_experience
from job_analysis.extraction import ExperienceReference
from job_analysis.preparation import prepare_job
from job_analysis.schemas import JobInput


class TestExperienceFields(unittest.TestCase):
    def test_annual_leave_is_not_numeric_professional_experience(self):
        for text in ["20 bezahlte Urlaubstage pro Jahr.", "30 paid vacation days per year."]:
            prepared = prepare_job(JobInput(title="Developer", description=text))
            reference = ExperienceReference(min_years=None, max_years=None, evidence_line=2, evidence_quote=text)
            self.assertIsNone(build_experience(reference, prepared))

    def test_annual_leave_does_not_hide_professional_years_elsewhere(self):
        text = "20 bezahlte Urlaubstage pro Jahr. Mindestens 5 Jahre Berufserfahrung."
        prepared = prepare_job(JobInput(title="Developer", description=text))
        reference = ExperienceReference(min_years=None, max_years=None, evidence_line=2,
                                        evidence_quote="20 bezahlte Urlaubstage pro Jahr.")
        with self.assertRaisesRegex(ValueError, "duration wording"):
            build_experience(reference, prepared)

    def test_explicit_empty_bounds_mean_absence_when_the_source_has_no_duration(self):
        text = "Python knowledge is required."
        prepared = prepare_job(JobInput(title="Developer", description=text))
        reference = ExperienceReference(min_years=None, max_years=None, evidence_line=2, evidence_quote=text)
        self.assertIsNone(build_experience(reference, prepared))

    def test_numeric_or_qualitative_duration_wording_prevents_empty_bound_normalization(self):
        for text in ["At least 5 years of experience.", "Five years of experience.",
                     "Mehrere Jahre Berufserfahrung.", "6 months of experience.", "5y experience."]:
            prepared = prepare_job(JobInput(title="Developer", description=text))
            reference = ExperienceReference(min_years=None, max_years=None, evidence_line=2, evidence_quote=text)
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "duration wording"):
                build_experience(reference, prepared)

    def test_year_counts_elsewhere_in_the_source_are_also_checked(self):
        prepared = prepare_job(JobInput(title="Developer", description="Python is required. At least 5 years of experience."))
        reference = ExperienceReference(min_years=None, max_years=None, evidence_line=2, evidence_quote="Python is required.")
        with self.assertRaisesRegex(ValueError, "duration wording"):
            build_experience(reference, prepared)

    def test_known_bounds_and_explicit_null_keep_their_meaning(self):
        text = "At least 5 years of experience."
        prepared = prepare_job(JobInput(title="Developer", description=text))
        reference = ExperienceReference(min_years=5, max_years=None, evidence_line=2, evidence_quote=text)
        self.assertEqual(build_experience(reference, prepared).min_years, 5)
        self.assertIsNone(build_experience(None, prepared))

    def test_empty_bounds_do_not_hide_a_false_source_quote(self):
        prepared = prepare_job(JobInput(title="Developer", description="Python is required."))
        reference = ExperienceReference(min_years=None, max_years=None, evidence_line=2, evidence_quote="Java is required.")
        with self.assertRaisesRegex(ValueError, "exact excerpt"):
            build_experience(reference, prepared)


if __name__ == "__main__":
    unittest.main()
