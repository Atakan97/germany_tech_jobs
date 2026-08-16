import unittest
from unittest.mock import MagicMock, patch
from models import Job
from storage.repository import JobRepository

# Tests for Amazon DynamoDB NoSQL repository
class TestDynamoDBRepository(unittest.TestCase):
    @patch("boto3.resource")
    def test_save_jobs_success(self, mock_boto_resource):
        # Setup mock DynamoDB table
        mock_table = MagicMock()
        mock_dynamodb = MagicMock()
        mock_dynamodb.Table.return_value = mock_table
        mock_boto_resource.return_value = mock_dynamodb

        repo = JobRepository(
            table_name="test_jobs",
            region_name="eu-central-1",
            aws_access_key_id="test_key",
            aws_secret_access_key="test_secret",
        )

        sample_jobs = [
            Job(
                source="Adzuna",
                query="python",
                job_id="adzuna:123",
                dedupe_key="key123",
                title="Python Developer",
                company="Tech Corp",
                location="Berlin",
                remote_guess=True,
                job_link="https://example.com/1",
                published_at="2026-08-16T00:00:00Z",
                description="Python engineer",
                salary_min=60000.0,
                match_score=5,
            )
        ]

        result = repo.save_jobs(sample_jobs)
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["saved"], 1)
        mock_table.put_item.assert_called_once()

    @patch("boto3.resource")
    def test_get_job_success(self, mock_boto_resource):
        mock_table = MagicMock()
        mock_table.get_item.return_value = {
            "Item": {
                "dedupe_key": "key123",
                "title": "Python Developer",
                "company": "Tech Corp",
            }
        }
        mock_dynamodb = MagicMock()
        mock_dynamodb.Table.return_value = mock_table
        mock_boto_resource.return_value = mock_dynamodb

        repo = JobRepository(table_name="test_jobs")
        item = repo.get_job("key123")

        self.assertIsNotNone(item)
        self.assertEqual(item["title"], "Python Developer")
        mock_table.get_item.assert_called_once_with(Key={"dedupe_key": "key123"})


if __name__ == "__main__":
    unittest.main()
