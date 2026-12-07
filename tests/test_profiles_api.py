import importlib.util
import time
import unittest

if any(importlib.util.find_spec(name) is None for name in ("moto", "fastapi", "langgraph", "tiktoken")):
    raise unittest.SkipTest("Install requirements-api-test.txt to run the API tests.")

from fastapi.testclient import TestClient
from job_analysis.cloudflare_client import CloudflareError
from job_analysis.request_budget import RequestLimitReached

import config
from api.app import create_app
from cv_profile.text_extraction import MAX_CV_FILE_BYTES
from storage import ProfileRepository
from tests.cv_helpers import (
    SAMPLE_CV_LINES, FakeProfileModel, ProfileTableTestCase, make_docx, make_pdf, valid_model_answer,
)

SAVED_FIELDS = {"profile_id", "status", "created_at", "updated_at", "expires_at",
                "profile_json", "masking_json"}


class ProfileApiTestCase(ProfileTableTestCase):
    def start_api(self, *model_answers, repository=None):
        self.model = FakeProfileModel(*model_answers)
        application = create_app(
            origins=[], profile_repository=repository or self.repository, profile_model_client=self.model,
        )
        self.api = TestClient(application)
        self.addCleanup(self.api.close)

    def upload(self, content=None, filename="cv.pdf", consent="true"):
        content = make_pdf(SAMPLE_CV_LINES) if content is None else content
        data = {} if consent is None else {"consent_to_cloudflare": consent}
        return self.api.post("/profiles", files={"cv_file": (filename, content)}, data=data)

    def saved_items(self):
        return self.repository.table.scan()["Items"]


class TestUploadCv(ProfileApiTestCase):
    def test_a_pdf_becomes_a_draft_profile(self):
        self.start_api(valid_model_answer())
        response = self.upload()
        self.assertEqual(response.status_code, 201, response.text)
        record = response.json()
        self.assertRegex(record["profile_id"], r"^[0-9a-f]{32}$")
        self.assertEqual(record["status"], "draft")
        self.assertEqual([skill["name"] for skill in record["profile"]["skills"]],
                         ["Python", "FastAPI", "Docker"])
        self.assertEqual(record["profile"]["seniority"], "junior")
        self.assertEqual(record["masking"], {"emails": 1, "phone_numbers": 1, "links": 1})

    def test_a_docx_file_works_too(self):
        self.start_api(valid_model_answer())
        response = self.upload(make_docx(SAMPLE_CV_LINES), "cv.docx")
        self.assertEqual(response.status_code, 201, response.text)

    def test_only_the_masked_text_is_sent_to_the_model(self):
        self.start_api(valid_model_answer())
        self.upload()
        sent_text = self.model.received_texts[0]
        for private_value in ("ada@example.com", "1234567", "github.com/ada"):
            self.assertNotIn(private_value, sent_text)
        for placeholder in ("[EMAIL]", "[PHONE]", "[LINK]"):
            self.assertIn(placeholder, sent_text)
        # The date range is not mistaken for a phone number.
        self.assertIn("06/2024 - 12/2024", sent_text)

    def test_neither_the_file_nor_its_text_is_saved(self):
        self.start_api(valid_model_answer())
        record = self.upload().json()
        item = self.saved_items()[0]
        self.assertEqual(set(item), SAVED_FIELDS)
        self.assertNotIn("Lovelace", str(item))
        self.assertNotIn("ada@example.com", str(item))
        expected_expiry = time.time() + config.PROFILE_RETENTION_DAYS * 86400
        self.assertAlmostEqual(int(item["expires_at"]), expected_expiry, delta=60)
        self.assertEqual(item["profile_id"], record["profile_id"])

    def test_without_consent_nothing_is_read_or_sent(self):
        self.start_api(valid_model_answer())
        for consent in ("false", None):
            with self.subTest(consent=consent):
                self.assertEqual(self.upload(consent=consent).status_code, 422)
        self.assertEqual(self.model.received_texts, [])
        self.assertEqual(self.saved_items(), [])

    def test_a_wrong_file_type_is_rejected_before_the_model_is_used(self):
        self.start_api(valid_model_answer())
        response = self.upload(b"plain text", "cv.txt")
        self.assertEqual(response.status_code, 422)
        self.assertIn("PDF or DOCX", response.json()["detail"])
        self.assertEqual(self.model.received_texts, [])

    def test_a_file_over_the_size_limit_returns_413(self):
        self.start_api(valid_model_answer())
        response = self.upload(b"%PDF-" + b"0" * MAX_CV_FILE_BYTES)
        self.assertEqual(response.status_code, 413)
        self.assertEqual(self.model.received_texts, [])

    def test_a_model_connection_error_is_a_502_and_saves_nothing(self):
        self.start_api(CloudflareError("Cloudflare connection failed or timed out."))
        response = self.upload()
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()["detail"], "Cloudflare connection failed or timed out.")
        self.assertEqual(self.saved_items(), [])

    def test_a_reached_usage_limit_is_a_429(self):
        self.start_api(RequestLimitReached("Cloudflare rate limit reached. Resume in at least 60 seconds."))
        response = self.upload()
        self.assertEqual(response.status_code, 429)
        self.assertIn("rate limit", response.json()["detail"])

    def test_an_answer_that_stays_invalid_is_a_502_and_saves_nothing(self):
        invented = {**valid_model_answer(),
                    "skills": [{"name": "Rust", "evidence_quote": "Wrote Rust drivers."}]}
        self.start_api(invented, invented)
        response = self.upload()
        self.assertEqual(response.status_code, 502)
        self.assertIn("could not be verified", response.json()["detail"])
        self.assertEqual(self.saved_items(), [])

    def test_a_missing_table_explains_how_to_create_it(self):
        missing_table = ProfileRepository(
            table_name="no_such_table", region_name="eu-central-1",
            aws_access_key_id="testing", aws_secret_access_key="testing",
        )
        self.start_api(valid_model_answer(), repository=missing_table)
        response = self.upload()
        self.assertEqual(response.status_code, 503)
        self.assertIn("create_profiles_table.py", response.json()["detail"])


class TestReadSaveAndDeleteProfile(ProfileApiTestCase):
    def setUp(self):
        super().setUp()
        self.start_api(valid_model_answer())
        self.record = self.upload().json()
        self.url = f"/profiles/{self.record['profile_id']}"

    def edited_profile(self):
        profile = self.record["profile"]
        return {
            "skills": [profile["skills"][0], {"name": "Git", "evidence": None}],
            "languages": profile["languages"],
            "years_of_experience": 1,
            "seniority": "junior",
            "preferred_locations": ["Berlin", "Hamburg"],
            "remote_only": True,
        }

    def test_the_draft_can_be_read_again(self):
        response = self.api.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), self.record)

    def test_an_unknown_or_malformed_profile_id(self):
        self.assertEqual(self.api.get("/profiles/" + "f" * 32).status_code, 404)
        self.assertEqual(self.api.get("/profiles/not-an-id").status_code, 422)

    def test_saving_the_reviewed_profile_confirms_it(self):
        response = self.api.put(self.url, json=self.edited_profile())
        self.assertEqual(response.status_code, 200, response.text)
        record = response.json()
        self.assertEqual(record["status"], "confirmed")
        self.assertEqual([skill["name"] for skill in record["profile"]["skills"]], ["Python", "Git"])
        self.assertIsNone(record["profile"]["skills"][1]["evidence"])
        self.assertEqual(record["profile"]["preferred_locations"], ["Berlin", "Hamburg"])
        self.assertTrue(record["profile"]["remote_only"])
        self.assertEqual(record["created_at"], self.record["created_at"])
        self.assertEqual(self.api.get(self.url).json(), record)

    def test_saving_an_unknown_profile_does_not_create_it(self):
        response = self.api.put("/profiles/" + "e" * 32, json=self.edited_profile())
        self.assertEqual(response.status_code, 404)
        self.assertEqual(len(self.saved_items()), 1)

    def test_invalid_profiles_are_rejected(self):
        broken_profiles = {
            "duplicate skill": {**self.edited_profile(), "skills": [{"name": "Git", "evidence": None},
                                                                  {"name": " git ", "evidence": None}]},
            "unknown seniority": {**self.edited_profile(), "seniority": "wizard"},
            "negative years": {**self.edited_profile(), "years_of_experience": -1},
            "empty location": {**self.edited_profile(), "preferred_locations": [""]},
            "too many skills": {**self.edited_profile(),
                                "skills": [{"name": f"Skill {number}", "evidence": None} for number in range(61)]},
            "extra field": {**self.edited_profile(), "email": "ada@example.com"},
        }
        for description, profile in broken_profiles.items():
            with self.subTest(description):
                self.assertEqual(self.api.put(self.url, json=profile).status_code, 422)
        self.assertEqual(self.api.get(self.url).json()["status"], "draft")

    def test_deleting_removes_the_profile_and_can_be_repeated(self):
        self.assertEqual(self.api.delete(self.url).status_code, 204)
        self.assertEqual(self.api.get(self.url).status_code, 404)
        self.assertEqual(self.api.delete(self.url).status_code, 204)
        self.assertEqual(self.saved_items(), [])

    def test_an_expired_profile_is_hidden_before_dynamodb_removes_it(self):
        self.repository.table.update_item(
            Key={"profile_id": self.record["profile_id"]},
            UpdateExpression="SET expires_at = :past", ExpressionAttributeValues={":past": int(time.time()) - 1},
        )
        self.assertEqual(self.api.get(self.url).status_code, 404)
        self.assertEqual(self.api.put(self.url, json=self.edited_profile()).status_code, 404)


if __name__ == "__main__":
    unittest.main()

