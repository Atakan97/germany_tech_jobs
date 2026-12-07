import boto3
from datetime import datetime, timedelta, timezone
from botocore.exceptions import ClientError
from typing import List, Dict, Any, Optional
from models import Job
import config
from services.job_dates import parse_publication_date, published_within_days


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
        outside_retention = 0
        now_iso = datetime.now(timezone.utc).isoformat()

        for job in jobs:
            if not published_within_days(job.published_at):
                outside_retention += 1
                continue
            job.published_at = parse_publication_date(job.published_at).isoformat()
            if not job.first_seen_at:
                job.first_seen_at = now_iso

            item = job.to_dynamodb_item()
            names = {}
            values = {}
            updates = []
            removals = []
            for field_name, value in job.to_dict().items():
                if field_name == "dedupe_key":
                    continue
                name_placeholder = "#" + field_name
                names[name_placeholder] = field_name
                if value is None:
                    removals.append(name_placeholder)
                    continue
                value_placeholder = ":" + field_name
                values[value_placeholder] = item[field_name]
                if field_name == "first_seen_at":
                    updates.append(f"{name_placeholder} = if_not_exists({name_placeholder}, {value_placeholder})")
                else:
                    updates.append(f"{name_placeholder} = {value_placeholder}")
            # Update collector fields without deleting saved analysis data.
            expression = "SET " + ", ".join(updates)
            if removals:
                expression += " REMOVE " + ", ".join(removals)
            self.table.update_item(
                Key={"dedupe_key": job.dedupe_key}, UpdateExpression=expression,
                ExpressionAttributeNames=names, ExpressionAttributeValues=values,
            )
            saved_count += 1

        return {
            "total": len(jobs),
            "saved": saved_count,
            "outside_retention": outside_retention,
        }

    def get_job(self, dedupe_key: str) -> Optional[Dict[str, Any]]:
        response = self.table.get_item(Key={"dedupe_key": dedupe_key}, ConsistentRead=True)
        return response.get("Item")

    def list_jobs_page(self, limit: int, start_key=None, posted_within_days=7):
        items = []
        current_time = datetime.now(timezone.utc)
        while len(items) < limit:
            arguments = {"Limit": limit - len(items)}
            if start_key is not None:
                arguments["ExclusiveStartKey"] = start_key
            page = self.table.scan(**arguments)
            items.extend(item for item in page["Items"]
                         if published_within_days(item.get("published_at"), posted_within_days, current_time))
            start_key = page.get("LastEvaluatedKey")
            if start_key is None:
                return {"Items": items}
        return {"Items": items, "LastEvaluatedKey": start_key}

    def delete_expired_jobs(self, dry_run=False, now=None):
        current_time = datetime.now(timezone.utc) if now is None else now
        cutoff = current_time - timedelta(days=config.JOB_RETENTION_DAYS)
        items = self.get_all_jobs()
        # Check all dates before deleting any record.
        expired = [item for item in items if item.get("published_at") is not None
                   and parse_publication_date(item["published_at"]) < cutoff]
        deleted = 0
        changed = 0
        if not dry_run:
            for item in expired:
                try:
                    self.table.delete_item(
                        Key={"dedupe_key": item["dedupe_key"]},
                        ConditionExpression="attribute_exists(dedupe_key) AND published_at = :published",
                        ExpressionAttributeValues={":published": item["published_at"]},
                    )
                    deleted += 1
                except ClientError as error:
                    if error.response["Error"]["Code"] != "ConditionalCheckFailedException":
                        raise
                    # A refreshed or already removed posting must not be deleted from an old scan.
                    changed += 1
        return {"scanned": len(items), "expired": len(expired), "deleted": deleted,
                "changed": changed, "undated": sum(item.get("published_at") is None for item in items)}

    def get_all_jobs(self) -> List[Dict[str, Any]]:
        response = self.table.scan()
        items = response["Items"]
        while "LastEvaluatedKey" in response:
            response = self.table.scan(ExclusiveStartKey=response["LastEvaluatedKey"])
            items.extend(response["Items"])
        return items

    def save_source_link_check(self, item, check):
        try:
            self.table.update_item(
                Key={"dedupe_key": item["dedupe_key"]},
                UpdateExpression="SET source_link_check = :check",
                ConditionExpression="attribute_exists(dedupe_key) AND job_link = :url",
                ExpressionAttributeValues={":check": check, ":url": item["job_link"]},
            )
        except ClientError as error:
            if error.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
            # A newer URL or a deleted posting must not receive this old check.
            return False
        return True
