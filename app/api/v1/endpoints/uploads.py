from io import BytesIO

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from sqlalchemy import select

from app.api.deps import CurrentUser, SessionDep
from app.models.upload_job import UploadJob, UploadJobStatus
from app.schemas.upload import UploadAccepted, UploadJobRead
from app.services.uploads import process_customer_upload


router = APIRouter()


@router.get("/customers/template")
async def customer_upload_template(_: CurrentUser) -> StreamingResponse:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "customers"
    sheet.append(["first_name", "last_name", "email", "phone", "address"])
    sheet.append(["Ada", "Lovelace", "ada@example.com", "+1-555-0101", "London"])

    buffer = BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=customer-upload-template.xlsx"},
    )


@router.post("/customers", response_model=UploadAccepted, status_code=status.HTTP_202_ACCEPTED)
async def upload_customers(
    background_tasks: BackgroundTasks,
    current_user: CurrentUser,
    db: SessionDep,
    file: UploadFile = File(...),
) -> UploadAccepted:
    if not file.filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Filename is required")

    extension = file.filename.rsplit(".", 1)[-1].lower()
    if extension not in {"csv", "xlsx", "xlsm"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only CSV and Excel files are supported")

    content = await file.read()
    job = UploadJob(user_id=current_user.id, filename=file.filename, status=UploadJobStatus.pending)
    db.add(job)
    await db.flush()
    await db.refresh(job)
    await db.commit()

    background_tasks.add_task(process_customer_upload, job.id, file.filename, content)
    return UploadAccepted(job_id=job.id, status=job.status, message="Upload accepted for processing")


@router.get("/customers/{job_id}", response_model=UploadJobRead)
async def get_customer_upload_job(_: CurrentUser, job_id: int, db: SessionDep) -> UploadJob:
    job = await db.scalar(select(UploadJob).where(UploadJob.id == job_id))
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Upload job not found")
    return job
