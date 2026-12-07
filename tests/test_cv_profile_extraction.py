import copy
import unittest

from job_analysis.cloudflare_client import CloudflareError

from cv_profile.extraction import (
    MAX_ATTEMPTS, ProfileExtractionError, extract_candidate_profile, seniority_from_years,
)
from tests.cv_helpers import SAMPLE_CV_TEXT, FakeProfileModel, valid_model_answer


def answer_with(**changes):
    answer = copy.deepcopy(valid_model_answer())
    answer.update(changes)
    return answer


class TestExtractCandidateProfile(unittest.TestCase):
    def test_a_valid_answer_becomes_a_profile(self):
        model = FakeProfileModel(valid_model_answer())
        profile = extract_candidate_profile(model, SAMPLE_CV_TEXT)
        self.assertEqual([skill.name for skill in profile.skills], ["Python", "FastAPI", "Docker"])
        self.assertEqual(profile.skills[2].evidence, "Deployed services with Docker.")
        self.assertEqual([(language.language, language.level) for language in profile.languages],
                         [("English", "fluent"), ("German", "B1")])
        self.assertEqual(profile.years_of_experience, 0)
        self.assertEqual(profile.seniority, "junior")
        # The CV rarely states these values, so the user sets them later.
        self.assertEqual(profile.preferred_locations, [])
        self.assertFalse(profile.remote_only)
        self.assertEqual(len(model.received_texts), 1)

    def test_skill_names_are_normalized_and_general_skills_are_dropped(self):
        cv_text = "Used Postgres and Node.JS.\nWeb development for small shops."
        answer = answer_with(skills=[
            {"name": "Postgres", "evidence_quote": "Used Postgres and Node.JS."},
            {"name": "nodejs", "evidence_quote": "Used Postgres and Node.JS."},
            {"name": "Web development", "evidence_quote": "Web development for small shops."},
        ], languages=[])
        profile = extract_candidate_profile(FakeProfileModel(answer), cv_text)
        self.assertEqual([skill.name for skill in profile.skills], ["PostgreSQL", "Node.js"])

    def test_duplicate_skills_and_languages_are_kept_once(self):
        answer = answer_with(skills=valid_model_answer()["skills"] * 2,
                             languages=valid_model_answer()["languages"] * 2)
        profile = extract_candidate_profile(FakeProfileModel(answer), SAMPLE_CV_TEXT)
        self.assertEqual(len(profile.skills), 3)
        self.assertEqual(len(profile.languages), 2)

    def test_a_quote_with_other_spacing_is_accepted_and_cleaned(self):
        answer = answer_with(skills=[{"name": "Docker", "evidence_quote": "Deployed  services\nwith docker."}],
                             languages=[])
        profile = extract_candidate_profile(FakeProfileModel(answer), SAMPLE_CV_TEXT)
        self.assertEqual(profile.skills[0].evidence, "Deployed services with docker.")

    def test_an_invented_quote_gets_one_correction_with_the_error_message(self):
        invented = answer_with(skills=[{"name": "Kubernetes", "evidence_quote": "Ran Kubernetes clusters."}])
        model = FakeProfileModel(invented, valid_model_answer())
        profile = extract_candidate_profile(model, SAMPLE_CV_TEXT)
        self.assertEqual(len(profile.skills), 3)
        self.assertEqual(model.received_feedback[0], [])
        self.assertIn("exact phrase", model.received_feedback[1][0])

    def test_a_skill_name_must_occur_in_its_quote(self):
        wrong_name = answer_with(skills=[{"name": "Kubernetes", "evidence_quote": "Deployed services with Docker."}])
        model = FakeProfileModel(wrong_name, valid_model_answer())
        extract_candidate_profile(model, SAMPLE_CV_TEXT)
        self.assertIn("must occur in its evidence quote", model.received_feedback[1][0])

    def test_a_language_level_must_be_written_in_its_quote(self):
        guessed = answer_with(languages=[{"language": "German", "level": "C1", "evidence_quote": "German: B1"}])
        model = FakeProfileModel(guessed, valid_model_answer())
        extract_candidate_profile(model, SAMPLE_CV_TEXT)
        self.assertIn("must be written in the evidence quote", model.received_feedback[1][0])

    def test_invalid_json_gets_a_correction(self):
        model = FakeProfileModel("not json", valid_model_answer())
        extract_candidate_profile(model, SAMPLE_CV_TEXT)
        self.assertEqual(len(model.received_texts), 2)
        self.assertTrue(model.received_feedback[1])

    def test_answers_that_stay_invalid_end_with_an_explicit_error(self):
        invented = answer_with(skills=[{"name": "Kubernetes", "evidence_quote": "Ran Kubernetes clusters."}])
        model = FakeProfileModel(invented, invented)
        with self.assertRaisesRegex(ProfileExtractionError, "could not be verified"):
            extract_candidate_profile(model, SAMPLE_CV_TEXT)
        self.assertEqual(len(model.received_texts), MAX_ATTEMPTS)

    def test_a_model_connection_error_is_not_hidden_or_retried(self):
        model = FakeProfileModel(CloudflareError("Cloudflare connection failed."), valid_model_answer())
        with self.assertRaisesRegex(CloudflareError, "connection failed"):
            extract_candidate_profile(model, SAMPLE_CV_TEXT)
        self.assertEqual(len(model.received_texts), 1)


class TestSeniorityFromYears(unittest.TestCase):
    def test_first_guess_from_the_years_of_experience(self):
        expected = {None: "junior", 0: "junior", 1: "junior", 2: "mid", 5: "mid", 6: "senior", 12: "senior"}
        for years, seniority in expected.items():
            with self.subTest(years=years):
                self.assertEqual(seniority_from_years(years), seniority)


if __name__ == "__main__":
    unittest.main()
