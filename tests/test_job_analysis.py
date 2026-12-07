import copy
import importlib.util
import json
import unittest

from pydantic import ValidationError

if importlib.util.find_spec("langgraph") is None:
    raise unittest.SkipTest("Install requirements-agent.txt to run the optional analyzer tests.")

from job_analysis import JobAnalysis, JobInput, analyze_job
from job_analysis.cloudflare_client import CloudflareError
from job_analysis.examples import compare_analysis
from job_analysis.preparation import prepare_job
from job_analysis.seniority import validate_title_seniority


JOB = JobInput(
    title="Junior Java Developer",
    description="Java is required. Python is optional. German is not required. "
                "At least 2 years of professional experience. Remote from Germany only.",
)


def valid_payload():
    return {
        "required_skills": [{"name": "Java", "evidence": "Java is required."}],
        "preferred_skills": [{"name": "Python", "evidence": "Python is optional."}],
        "languages": [{"language": "German", "requirement": "not_required", "level": None,
                       "evidence": "German is not required."}],
        "experience": {"min_years": 2, "max_years": None,
                       "evidence": "At least 2 years of professional experience."},
        "remote": {"mode": "remote", "locations": ["Germany"],
                   "evidence": "Remote from Germany only."},
        "seniority": {"level": "junior", "evidence": "Junior Java Developer"},
    }


def valid_extraction():
    return {
        "required_skills": [{"name": "Java", "evidence_line": 2, "evidence_quote": "Java is required."}],
        "preferred_skills": [{"name": "Python", "evidence_line": 3, "evidence_quote": "Python is optional."}],
        "skill_groups": [], "excluded_skills": [],
        "languages": [{"language": "German", "requirement": "not_required", "level": None,
                       "evidence_line": 4, "evidence_quote": "German is not required."}],
        "experience": {"min_years": 2, "max_years": None, "evidence_line": 5,
                       "evidence_quote": "At least 2 years of professional experience."},
        "remote": {"mode": "remote", "locations": [{"name": "Germany", "evidence_line": 6,
                       "evidence_quote": "Remote from Germany only."}], "evidence_line": 6,
                   "evidence_quote": "Remote from Germany only."},
    }


class FakeClient:
    model = "@cf/openai/gpt-oss-120b"

    def __init__(self, *responses):
        self.responses = iter(responses)
        self.feedback = []

    def extract(self, job, feedback, request_budget=None):
        if request_budget is not None:
            request_budget.reserve_request()
        self.feedback.append(list(feedback))
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response, {"prompt_tokens": 100, "output_tokens": 200}


class TestAnalysisContract(unittest.TestCase):
    def test_valid_evidence_and_api_serialization(self):
        result = analyze_job(JOB, FakeClient(json.dumps(valid_extraction())))
        self.assertEqual(result.status, "completed")
        self.assertEqual(result.attempts, 1)
        data = json.loads(result.model_dump_json())
        self.assertEqual(data["analysis"]["languages"][0]["requirement"], "not_required")
        self.assertEqual(len(data["source_hash"]), 64)

    def test_invalid_json_is_retried_once_with_feedback(self):
        client = FakeClient("not JSON", json.dumps(valid_extraction()))
        result = analyze_job(JOB, client)
        self.assertEqual(result.status, "completed")
        self.assertEqual(result.attempts, 2)
        self.assertTrue(client.feedback[1])
        self.assertEqual(result.errors, [])

    def test_unknown_source_line_is_rejected(self):
        payload = valid_extraction()
        payload["required_skills"][0]["evidence_line"] = 99
        client = FakeClient(json.dumps(payload), json.dumps(payload))
        result = analyze_job(JOB, client)
        self.assertEqual(result.status, "failed")
        self.assertIsNone(result.analysis)
        self.assertEqual(result.attempts, 2)
        self.assertIn("Source line 99 does not exist", result.errors[0])

    def test_transport_error_does_not_repeat_a_long_request(self):
        result = analyze_job(JOB, FakeClient(CloudflareError("server unavailable")))
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.attempts, 1)

    def test_usage_includes_both_validation_attempts(self):
        result = analyze_job(JOB, FakeClient("not JSON", json.dumps(valid_extraction())))
        self.assertEqual(result.prompt_tokens, 200)
        self.assertEqual(result.output_tokens, 400)

    def test_missing_information_remains_null_or_empty(self):
        payload = {"required_skills": [], "preferred_skills": [], "skill_groups": [], "excluded_skills": [], "languages": [],
                   "experience": None, "remote": {"mode": "unspecified", "locations": [],
                                                   "evidence_line": None, "evidence_quote": None}}
        job = JobInput(title="Developer", description="Build software for our customers.")
        result = analyze_job(job, FakeClient(json.dumps(payload)))
        self.assertEqual(result.status, "completed")
        self.assertIsNone(result.analysis.experience)
        self.assertEqual(result.analysis.remote.mode, "unspecified")

    def test_required_and_preferred_cannot_conflict(self):
        payload = valid_payload()
        payload["preferred_skills"] = copy.deepcopy(payload["required_skills"])
        with self.assertRaises(ValidationError):
            JobAnalysis.model_validate(payload)

    def test_reversed_experience_range_is_rejected(self):
        payload = valid_payload()
        payload["experience"]["max_years"] = 1
        with self.assertRaises(ValidationError):
            JobAnalysis.model_validate(payload)

    def test_remote_claim_requires_evidence(self):
        payload = valid_payload()
        payload["remote"]["evidence"] = None
        with self.assertRaises(ValidationError):
            JobAnalysis.model_validate(payload)

    def test_missing_language_level_uses_json_null(self):
        payload = valid_payload()
        payload["languages"][0]["level"] = "null"
        with self.assertRaises(ValidationError):
            JobAnalysis.model_validate(payload)

    def test_evaluation_detects_an_invented_language_level(self):
        payload = valid_payload()
        payload["languages"][0]["level"] = "C1"
        expected = {"required_skills": ["Java"], "preferred_skills": ["Python"],
                    "languages": {"German": "not_required"}, "experience": [2, None],
                    "remote_mode": "remote", "remote_locations": ["Germany"],
                    "seniority": "junior"}
        checks = compare_analysis(JobAnalysis.model_validate(payload), expected)
        self.assertFalse(checks["level_German"])
        self.assertTrue(all(value for key, value in checks.items() if key != "level_German"))

    def test_missing_language_does_not_pass_a_null_level_check(self):
        payload = valid_payload()
        payload["languages"] = []
        expected = {"required_skills": ["Java"], "preferred_skills": ["Python"],
                    "languages": {"German": "not_required"}, "experience": [2, None],
                    "remote_mode": "remote", "remote_locations": ["Germany"],
                    "seniority": "junior"}
        checks = compare_analysis(JobAnalysis.model_validate(payload), expected)
        self.assertFalse(checks["languages"])
        self.assertFalse(checks["level_German"])

    def test_whitespace_and_case_are_allowed_in_evidence(self):
        payload = valid_payload()
        payload["required_skills"][0]["evidence"] = "java   is required."
        JobAnalysis.model_validate(payload).validate_evidence(JOB)

    def test_oversized_or_blank_input_is_rejected(self):
        for text in [" ", "a" * 8001]:
            with self.subTest(length=len(text)), self.assertRaises(ValidationError):
                JobInput(title="Developer", description=text)


class TestTitleSeniority(unittest.TestCase):
    def test_german_internship_titles_are_recognized(self):
        for title in ["Praktikum Softwareentwicklung", "Pflichtpraktikum IT",
                      "Praktikant*in", "Praktikantin Softwareentwicklung"]:
            with self.subTest(title=title):
                validate_title_seniority(title, "intern")
                with self.assertRaisesRegex(ValueError, "explicitly states intern"):
                    validate_title_seniority(title, "unspecified")

    def test_student_and_junior_titles_are_different_roles(self):
        for title in ["Werkstudent*in Softwareentwicklung", "Werkstudentin IT",
                      "Werkstudium Entwicklung", "Working Student Software Engineering"]:
            with self.subTest(title=title):
                validate_title_seniority(title, "working_student")
                with self.assertRaisesRegex(ValueError, "working_student"):
                    validate_title_seniority(title, "intern")
        validate_title_seniority("Junior Developer", "junior")

    def test_internal_and_international_do_not_mean_intern(self):
        validate_title_seniority("Internal Tools Engineer", "unspecified")
        validate_title_seniority("International Junior Developer", "junior")

    def test_title_with_role_alternatives_needs_unspecified(self):
        validate_title_seniority("Intern / Working Student Developer", "unspecified")
        with self.assertRaisesRegex(ValueError, "no single clear role"):
            validate_title_seniority("Junior / Senior Developer", "junior")

    def test_intern_title_is_read_without_asking_the_model(self):
        job = JobInput(title="Praktikum Softwareentwicklung", description="Build software with us.")
        extraction = {"required_skills": [], "preferred_skills": [], "skill_groups": [], "excluded_skills": [], "languages": [],
                      "experience": None,
                      "remote": {"mode": "unspecified", "locations": [], "evidence_line": None, "evidence_quote": None}}
        client = FakeClient(json.dumps(extraction))

        result = analyze_job(job, client)

        self.assertEqual(result.status, "completed")
        self.assertEqual(result.attempts, 1)
        self.assertEqual(result.analysis.seniority.level, "intern")
        self.assertEqual(result.analysis.seniority.evidence, job.title)

    def test_student_title_takes_priority_over_intern_wording_in_the_body(self):
        job = JobInput(title="Werkstudent Softwareentwicklung", description="As an intern, build software with us.")
        payload = {"required_skills": [], "preferred_skills": [], "skill_groups": [], "excluded_skills": [], "languages": [],
                   "experience": None,
                   "remote": {"mode": "unspecified", "locations": [], "evidence_line": None, "evidence_quote": None}}
        client = FakeClient(json.dumps(payload))

        result = analyze_job(job, client)

        self.assertEqual(result.status, "completed")
        self.assertEqual(result.attempts, 1)
        self.assertEqual(result.analysis.seniority.level, "working_student")


if __name__ == "__main__":
    unittest.main()
