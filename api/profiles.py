"""Routes for the CV profile: upload a CV, review the profile, save it and delete it."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, Path, Response, UploadFile

from cv_profile.schemas import CandidateProfile, ProfileRecord
from cv_profile.service import ProfileService
from cv_profile.text_extraction import MAX_CV_FILE_BYTES, CvFileTooLargeError

PROFILE_ID_PATTERN = r"^[0-9a-f]{32}$"


def create_profile_router(get_profile_service) -> APIRouter:
    router = APIRouter(prefix="/profiles")

    @router.post("", response_model=ProfileRecord, status_code=201)
    def upload_cv(cv_file: UploadFile = File(),
                  consent_to_cloudflare: bool = Form(),
                  service: ProfileService = Depends(get_profile_service)):
        # The user must agree before any CV text is sent to Cloudflare.
        if not consent_to_cloudflare:
            raise HTTPException(
                status_code=422,
                detail="Agree to send the masked CV text to Cloudflare Workers AI to continue.",
            )
        # Read one byte more than the limit, so a larger file is noticed without loading all of it.
        file_content = cv_file.file.read(MAX_CV_FILE_BYTES + 1)
        if len(file_content) > MAX_CV_FILE_BYTES:
            raise CvFileTooLargeError(f"The file is larger than {MAX_CV_FILE_BYTES // (1024 * 1024)} MB.")
        return service.create_profile_from_cv(file_content, cv_file.filename or "")

    @router.get("/{profile_id}", response_model=ProfileRecord)
    def get_profile(profile_id: str = Path(pattern=PROFILE_ID_PATTERN),
                    service: ProfileService = Depends(get_profile_service)):
        return service.get_profile(profile_id)

    @router.put("/{profile_id}", response_model=ProfileRecord)
    def save_profile(profile: CandidateProfile,
                     profile_id: str = Path(pattern=PROFILE_ID_PATTERN),
                     service: ProfileService = Depends(get_profile_service)):
        return service.save_profile(profile_id, profile)

    @router.delete("/{profile_id}", status_code=204)
    def delete_profile(profile_id: str = Path(pattern=PROFILE_ID_PATTERN),
                       service: ProfileService = Depends(get_profile_service)):
        service.delete_profile(profile_id)
        return Response(status_code=204)

    return router

