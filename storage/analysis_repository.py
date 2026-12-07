"""Store analysis state on the existing job item with conditional updates."""

from decimal import Decimal

from boto3.dynamodb.conditions import Attr
from botocore.exceptions import ClientError


def to_dynamodb(value):
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {key: to_dynamodb(item) for key, item in value.items()}
    if isinstance(value, list):
        return [to_dynamodb(item) for item in value]
    return value


def from_dynamodb(value):
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dict):
        return {key: from_dynamodb(item) for key, item in value.items()}
    if isinstance(value, list):
        return [from_dynamodb(item) for item in value]
    return value


def job_source_condition(job_item):
    names = {"#key": "dedupe_key", "#title": "title", "#description": "description", "#location": "location"}
    values = {":title": job_item["title"], ":description": job_item["description"]}
    condition = "attribute_exists(#key) AND #title = :title AND #description = :description"
    if "location" in job_item:
        values[":location"] = job_item["location"]
        condition += " AND #location = :location"
    else:
        condition += " AND attribute_not_exists(#location)"
    return condition, names, values


class AnalysisRepository:
    def __init__(self, table):
        self.table = table

    def conditional_update(self, job_key, record, condition, names, values) -> bool:
        names["#analysis"] = "job_analysis"
        values[":analysis"] = to_dynamodb(record.model_dump())
        try:
            self.table.update_item(
                Key={"dedupe_key": job_key}, UpdateExpression="SET #analysis = :analysis",
                ConditionExpression=condition,
                ExpressionAttributeNames=names, ExpressionAttributeValues=values,
            )
        except ClientError as error:
            if error.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
            # Another request or worker changed the item. Its newer state wins.
            return False
        return True

    def enqueue(self, job_item, record, previous_id) -> bool:
        condition, names, values = job_source_condition(job_item)
        if previous_id is None:
            condition += " AND attribute_not_exists(#analysis)"
        else:
            names["#id"] = "id"
            values[":previous_id"] = previous_id
            condition += " AND #analysis.#id = :previous_id"
        return self.conditional_update(job_item["dedupe_key"], record, condition, names, values)

    def claim(self, job_item, record, now) -> bool:
        condition, names, values = job_source_condition(job_item)
        names.update({"#id": "id", "#status": "status", "#next": "next_attempt_at", "#lease": "lease_expires_at"})
        values.update({":id": record.id, ":pending": "pending", ":running": "running", ":now": now})
        condition += (" AND #analysis.#id = :id AND ((#analysis.#status = :pending AND #analysis.#next <= :now)"
                      " OR (#analysis.#status = :running AND #analysis.#lease <= :now))")
        return self.conditional_update(job_item["dedupe_key"], record, condition, names, values)

    def finish(self, job_key, record, worker_id) -> bool:
        condition = "#analysis.#id = :id AND #analysis.#worker = :worker AND #analysis.#status = :running"
        return self.conditional_update(
            job_key, record, condition, {"#id": "id", "#worker": "worker_id", "#status": "status"},
            {":id": record.id, ":worker": worker_id, ":running": "running"},
        )

    def list_ready_page(self, now, start_key=None):
        ready = (Attr("job_analysis.status").eq("pending") & Attr("job_analysis.next_attempt_at").lte(now))
        expired = (Attr("job_analysis.status").eq("running") & Attr("job_analysis.lease_expires_at").lte(now))
        arguments = {"Limit": 100, "FilterExpression": ready | expired}
        if start_key is not None:
            arguments["ExclusiveStartKey"] = start_key
        return self.table.scan(**arguments)
