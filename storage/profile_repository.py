"""Save CV profiles in their own DynamoDB table."""

import boto3
from botocore.exceptions import ClientError

import config


class ProfileRepository:
    def __init__(
        self,
        table_name: str = config.PROFILES_TABLE_NAME,
        region_name: str = config.AWS_REGION,
        aws_access_key_id: str | None = config.AWS_ACCESS_KEY_ID,
        aws_secret_access_key: str | None = config.AWS_SECRET_ACCESS_KEY,
    ):
        explicit_credentials = {}
        if aws_access_key_id and aws_secret_access_key:
            explicit_credentials = {
                "aws_access_key_id": aws_access_key_id,
                "aws_secret_access_key": aws_secret_access_key,
            }
        dynamodb = boto3.resource("dynamodb", region_name=region_name, **explicit_credentials)
        self.table = dynamodb.Table(table_name)

    def save_new_profile(self, item: dict) -> None:
        self.table.put_item(Item=item, ConditionExpression="attribute_not_exists(profile_id)")

    def get_profile(self, profile_id: str) -> dict | None:
        response = self.table.get_item(Key={"profile_id": profile_id}, ConsistentRead=True)
        return response.get("Item")

    def update_profile(self, profile_id: str, status: str, profile_json: str,
                       updated_at: str, expires_at: int) -> bool:
        try:
            self.table.update_item(
                Key={"profile_id": profile_id},
                # "status" is a reserved word in DynamoDB, so it needs a name placeholder.
                UpdateExpression=("SET #status = :status, profile_json = :profile_json, "
                                  "updated_at = :updated_at, expires_at = :expires_at"),
                ConditionExpression="attribute_exists(profile_id)",
                ExpressionAttributeNames={"#status": "status"},
                ExpressionAttributeValues={
                    ":status": status, ":profile_json": profile_json,
                    ":updated_at": updated_at, ":expires_at": expires_at,
                },
            )
        except ClientError as error:
            if error.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
            # The profile was deleted or expired while the user edited it.
            return False
        return True

    def delete_profile(self, profile_id: str) -> None:
        self.table.delete_item(Key={"profile_id": profile_id})

