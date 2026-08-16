import boto3
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from models import Job
import config


# Adjusts saving and querying job data in Amazon DynamoDB NoSQL
class JobRepository:
    def __init__(
        self,
        table_name: str = config.DYNAMODB_TABLE_NAME,
        region_name: str = config.AWS_REGION,
        aws_access_key_id: Optional[str] = config.AWS_ACCESS_KEY_ID,
        aws_secret_access_key: Optional[str] = config.AWS_SECRET_ACCESS_KEY,
    ):
        self.table_name = table_name

        if aws_access_key_id and aws_secret_access_key:
            self.dynamodb = boto3.resource(
                "dynamodb",
                region_name=region_name,
                aws_access_key_id=aws_access_key_id,
                aws_secret_access_key=aws_secret_access_key,
            )
        else:
            self.dynamodb = boto3.resource("dynamodb", region_name=region_name)

        self.table = self.dynamodb.Table(self.table_name)

    def save_jobs(self, jobs: List[Job]) -> Dict[str, int]:
        saved_count = 0
        now_iso = datetime.now(timezone.utc).isoformat()

        for job in jobs:
            if not job.first_seen_at:
                job.first_seen_at = now_iso

            item = job.to_dynamodb_item()

            try:
                self.table.put_item(Item=item)
                saved_count += 1
            except Exception as e:
                print(f"Error saving job '{job.title}' to DynamoDB: {e}")

        return {
            "total": len(jobs),
            "saved": saved_count,
        }

    def get_job(self, dedupe_key: str) -> Optional[Dict[str, Any]]:
        try:
            response = self.table.get_item(Key={"dedupe_key": dedupe_key})
            return response.get("Item")
        except Exception as e:
            print(f"Error getting job '{dedupe_key}' from DynamoDB: {e}")
            return None

    def get_all_jobs(self) -> List[Dict[str, Any]]:
        try:
            response = self.table.scan()
            items = response.get("Items", [])

            while "LastEvaluatedKey" in response:
                response = self.table.scan(ExclusiveStartKey=response["LastEvaluatedKey"])
                items.extend(response.get("Items", []))

            return items
        except Exception as e:
            print(f"Error scanning DynamoDB table: {e}")
            return []
