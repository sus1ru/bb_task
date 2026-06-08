from app.models.upload_job import UploadJobStatus
from pydantic import BaseModel


class UploadJobRead(BaseModel):
    id: int
    filename: str
    status: UploadJobStatus
    total_records: int
    successful_records: int
    failed_records: int
    error_report: str | None

    model_config = {"from_attributes": True}

class UploadAccepted(BaseModel):
    job_id: int
    status: UploadJobStatus
    message: str

