"""Create the DynamoDB table for CV profiles. Run it once: python create_profiles_table.py"""

import argparse

import boto3
from botocore.exceptions import ClientError

import config


def create_profiles_table(dynamodb_client, table_name: str) -> bool:
    """Create the table and turn on the automatic deletion of old profiles.

    Returns False when the table already exists. The existing table is not changed.
    """
    try:
        dynamodb_client.create_table(
            TableName=table_name,
            KeySchema=[{"AttributeName": "profile_id", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "profile_id", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
    except ClientError as error:
        if error.response["Error"]["Code"] != "ResourceInUseException":
            raise
        return False

    dynamodb_client.get_waiter("table_exists").wait(TableName=table_name)
    # DynamoDB deletes an item some time after its "expires_at" time (a Unix time in seconds).
    dynamodb_client.update_time_to_live(
        TableName=table_name,
        TimeToLiveSpecification={"Enabled": True, "AttributeName": "expires_at"},
    )
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--table-name", default=config.PROFILES_TABLE_NAME)
    arguments = parser.parse_args()

    explicit_credentials = {}
    if config.AWS_ACCESS_KEY_ID and config.AWS_SECRET_ACCESS_KEY:
        explicit_credentials = {
            "aws_access_key_id": config.AWS_ACCESS_KEY_ID,
            "aws_secret_access_key": config.AWS_SECRET_ACCESS_KEY,
        }
    dynamodb_client = boto3.client("dynamodb", region_name=config.AWS_REGION, **explicit_credentials)

    if create_profiles_table(dynamodb_client, arguments.table_name):
        print(f"Created table {arguments.table_name} in {config.AWS_REGION} with automatic profile expiry.")
    else:
        print(f"Table {arguments.table_name} already exists. Nothing was changed.")


if __name__ == "__main__":
    main()

