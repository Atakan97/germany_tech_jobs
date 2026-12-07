"""Create, read, save and delete the CV profile of the user."""

import uuid
from datetime import datetime, timedelta, timezone

import config

from .extraction import extract_candidate_profile
from .masking import mask_personal_data
from .schemas import CandidateProfile, MaskingSummary, ProfileRecord
from .text_extraction import extract_cv_text


class ProfileNotFoundError(LookupError):
    """The profile does not exist, or it has expired."""


class ProfileNotConfirmedError(RuntimeError):
    """The user has not reviewed and saved the profile yet."""


def calculate_expiry_timestamp(now: datetime) -> int:
    return int((now + timedelta(days=config.PROFILE_RETENTION_DAYS)).timestamp())


def build_record(item: dict) -> ProfileRecord:
    expires_at = datetime.fromtimestamp(int(item["expires_at"]), timezone.utc)
    return ProfileRecord(
        profile_id=item["profile_id"],
        status=item["status"],
        created_at=item["created_at"],
        updated_at=item["updated_at"],
        expires_at=expires_at.isoformat(),
        profile=CandidateProfile.model_validate_json(item["profile_json"]),
        masking=MaskingSummary.model_validate_json(item["masking_json"]),
    )


class ProfileService:
    def __init__(self, repository, model_client):
        self.repository = repository
        self.model_client = model_client

    def create_profile_from_cv(self, file_content: bytes, filename: str) -> ProfileRecord:
        cv_text = extract_cv_text(file_content, filename)
        masked_cv = mask_personal_data(cv_text)
        # Only the masked text is sent to the model. Neither the file nor its text is saved.
        profile = extract_candidate_profile(self.model_client, masked_cv.text)

        now = datetime.now(timezone.utc)
        item = {
            "profile_id": uuid.uuid4().hex,
            "status": "draft",
            "created_at": now.isoformat(),
            "updated_at": now.isoformat(),
            "expires_at": calculate_expiry_timestamp(now),
            "profile_json": profile.model_dump_json(),
            "masking_json": masked_cv.summary.model_dump_json(),
        }
        self.repository.save_new_profile(item)
        return build_record(item)

    def get_profile(self, profile_id: str) -> ProfileRecord:
        return build_record(self.get_existing_item(profile_id))

    def get_confirmed_profile(self, profile_id: str) -> ProfileRecord:
        """Return the profile only after the user has reviewed and saved it."""
        record = self.get_profile(profile_id)
        if record.status != "confirmed":
            raise ProfileNotConfirmedError("Review and save your profile before matching roles.")
        return record

    def save_profile(self, profile_id: str, profile: CandidateProfile) -> ProfileRecord:
        self.get_existing_item(profile_id)
        now = datetime.now(timezone.utc)
        was_updated = self.repository.update_profile(
            profile_id, "confirmed", profile.model_dump_json(),
            now.isoformat(), calculate_expiry_timestamp(now),
        )
        if not was_updated:
            raise ProfileNotFoundError("The profile no longer exists.")
        return self.get_profile(profile_id)

    def delete_profile(self, profile_id: str) -> None:
        # Deleting a profile that is already gone is not an error. The result is the same.
        self.repository.delete_profile(profile_id)

    def get_existing_item(self, profile_id: str) -> dict:
        item = self.repository.get_profile(profile_id)
        # DynamoDB removes expired items later, so the expiry time is checked here as well.
        if item is None or int(item["expires_at"]) <= datetime.now(timezone.utc).timestamp():
            raise ProfileNotFoundError("The profile does not exist or has expired.")
        return item

