import importlib.util

if any(importlib.util.find_spec(name) is None for name in ("moto", "fastapi", "langgraph", "tiktoken")):
    import unittest
    raise unittest.SkipTest("Install requirements-api-test.txt to run the API tests.")

from fastapi.testclient import TestClient

from api.app import create_app
from tests.api_helpers import DynamoDBTestCase


class TestJobSearchAPI(DynamoDBTestCase):
    def setUp(self):
        super().setUp()
        self.save_job("junior-python", title="Junior Python Developer",
                      description="Python and Docker.", location="Berlin", remote_guess=True)
        self.save_job("mid-java", title="Java Developer",
                      description="Spring Boot services.", location="Hamburg")
        self.api = TestClient(create_app(self.repository, self.client, []))
        self.addCleanup(self.api.close)

    def search(self, **parameters):
        response = self.api.get("/jobs/search", params=parameters)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_search_route_is_not_read_as_a_job_key(self):
        response = self.api.get("/jobs/search")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["total_count"], 2)

    def test_keywords_find_the_matching_job(self):
        result = self.search(keywords="python, docker")
        self.assertEqual([job["dedupe_key"] for job in result["items"]], ["junior-python"])
        self.assertEqual(result["total_count"], 1)
        self.assertIsNone(result["next_offset"])

    def test_all_filters_are_sent_to_the_search(self):
        result = self.search(location="berlin", remote_only="true", seniority="junior",
                             posted_within_days=1)
        self.assertEqual([job["dedupe_key"] for job in result["items"]], ["junior-python"])
        self.assertEqual(self.search(seniority="mid")["items"][0]["dedupe_key"], "mid-java")

    def test_pages_use_an_offset(self):
        first_page = self.search(limit=1)
        self.assertEqual(first_page["total_count"], 2)
        self.assertEqual(first_page["next_offset"], 1)
        second_page = self.search(limit=1, offset=first_page["next_offset"])
        self.assertIsNone(second_page["next_offset"])
        keys = {first_page["items"][0]["dedupe_key"], second_page["items"][0]["dedupe_key"]}
        self.assertEqual(keys, {"junior-python", "mid-java"})

    def test_old_saved_score_is_not_part_of_the_response(self):
        # Jobs that were saved before the personal score was removed still have this attribute.
        self.repository.table.update_item(
            Key={"dedupe_key": "junior-python"},
            UpdateExpression="SET match_score = :score",
            ExpressionAttributeValues={":score": 7},
        )
        result = self.search()
        self.assertEqual(result["total_count"], 2)
        for job in result["items"]:
            self.assertNotIn("match_score", job)
        detail = self.api.get("/jobs/junior-python").json()
        self.assertNotIn("match_score", detail)

    def test_invalid_filter_values_return_422(self):
        for parameters in ({"seniority": "senior"}, {"posted_within_days": 5},
                           {"offset": -1}, {"limit": 0}):
            with self.subTest(parameters=parameters):
                response = self.api.get("/jobs/search", params=parameters)
                self.assertEqual(response.status_code, 422)

