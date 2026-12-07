import time
import unittest

from botocore.exceptions import ClientError

from tests.cv_helpers import ProfileTableTestCase


def profile_item(profile_id="a" * 32, **changes):
    item = {
        "profile_id": profile_id, "status": "draft",
        "created_at": "2026-11-10T10:00:00+00:00", "updated_at": "2026-11-10T10:00:00+00:00",
        "expires_at": int(time.time()) + 3600,
        "profile_json": '{"skills": []}', "masking_json": '{"emails": 0}',
    }
    item.update(changes)
    return item


class TestProfilesTable(ProfileTableTestCase):
    def test_the_table_has_the_profile_id_key_and_automatic_expiry(self):
        table = self.dynamodb_client.describe_table(TableName=self.TABLE_NAME)["Table"]
        self.assertEqual(table["KeySchema"], [{"AttributeName": "profile_id", "KeyType": "HASH"}])
        expiry = self.dynamodb_client.describe_time_to_live(TableName=self.TABLE_NAME)
        self.assertEqual(expiry["TimeToLiveDescription"]["AttributeName"], "expires_at")
        self.assertIn(expiry["TimeToLiveDescription"]["TimeToLiveStatus"], {"ENABLING", "ENABLED"})

    def test_creating_the_table_again_changes_nothing_and_says_so(self):
        from create_profiles_table import create_profiles_table
        self.assertFalse(create_profiles_table(self.dynamodb_client, self.TABLE_NAME))


class TestProfileRepository(ProfileTableTestCase):
    def test_a_saved_profile_can_be_read(self):
        self.repository.save_new_profile(profile_item())
        item = self.repository.get_profile("a" * 32)
        self.assertEqual(item["status"], "draft")
        self.assertEqual(item["profile_json"], '{"skills": []}')

    def test_an_unknown_profile_is_none(self):
        self.assertIsNone(self.repository.get_profile("b" * 32))

    def test_an_existing_profile_id_is_not_overwritten(self):
        self.repository.save_new_profile(profile_item())
        with self.assertRaises(ClientError) as context:
            self.repository.save_new_profile(profile_item(status="confirmed"))
        self.assertEqual(context.exception.response["Error"]["Code"], "ConditionalCheckFailedException")
        self.assertEqual(self.repository.get_profile("a" * 32)["status"], "draft")

    def test_update_changes_the_profile_and_keeps_the_creation_time(self):
        self.repository.save_new_profile(profile_item())
        was_updated = self.repository.update_profile(
            "a" * 32, "confirmed", '{"skills": [1]}', "2026-11-11T10:00:00+00:00", 123456,
        )
        item = self.repository.get_profile("a" * 32)
        self.assertTrue(was_updated)
        self.assertEqual((item["status"], item["profile_json"]), ("confirmed", '{"skills": [1]}'))
        self.assertEqual(item["created_at"], "2026-11-10T10:00:00+00:00")
        self.assertEqual(item["updated_at"], "2026-11-11T10:00:00+00:00")

    def test_update_does_not_create_a_missing_profile(self):
        was_updated = self.repository.update_profile("c" * 32, "confirmed", "{}", "2026-11-11", 1)
        self.assertFalse(was_updated)
        self.assertIsNone(self.repository.get_profile("c" * 32))

    def test_a_deleted_profile_is_gone_and_deleting_again_is_fine(self):
        self.repository.save_new_profile(profile_item())
        self.repository.delete_profile("a" * 32)
        self.repository.delete_profile("a" * 32)
        self.assertIsNone(self.repository.get_profile("a" * 32))


if __name__ == "__main__":
    unittest.main()

