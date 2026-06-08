import asyncio
import csv
import json
from io import BytesIO, StringIO
from typing import Any

from openpyxl import load_workbook
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models.customer import Customer
from app.models.upload_job import UploadJob, UploadJobStatus
from app.schemas.customer import CustomerCreate


REQUIRED_COLUMNS = {"first_name", "last_name", "email"}
OPTIONAL_COLUMNS = {"phone", "address"}
ALL_COLUMNS = REQUIRED_COLUMNS | OPTIONAL_COLUMNS


def _normalize_row(row: dict[str, Any], row_number: int) -> tuple[CustomerCreate | None, dict[str, Any] | None]:
    normalized = {str(key).strip(): value for key, value in row.items() if key is not None}
    unknown = set(normalized) - ALL_COLUMNS
    missing = [column for column in REQUIRED_COLUMNS if normalized.get(column) in (None, "")]
    if unknown:
        return None, {"row": row_number, "error": f"Unknown columns: {', '.join(sorted(unknown))}"}
    if missing:
        return None, {"row": row_number, "error": f"Missing required columns: {', '.join(sorted(missing))}"}

    try:
        payload = CustomerCreate(
            first_name=str(normalized["first_name"]).strip(),
            last_name=str(normalized["last_name"]).strip(),
            email=str(normalized["email"]).strip().lower(),
            phone=str(normalized["phone"]).strip() if normalized.get("phone") not in (None, "") else None,
            address=str(normalized["address"]).strip() if normalized.get("address") not in (None, "") else None,
        )
    except ValidationError as exc:
        return None, {"row": row_number, "error": exc.errors()}
    return payload, None


def _parse_csv(content: bytes) -> list[tuple[int, dict[str, Any]]]:
    text = content.decode("utf-8-sig")
    reader = csv.DictReader(StringIO(text))
    return [(index, row) for index, row in enumerate(reader, start=2)]


def _parse_excel(content: bytes) -> list[tuple[int, dict[str, Any]]]:
    workbook = load_workbook(BytesIO(content), read_only=True, data_only=True)
    sheet = workbook.active
    rows = sheet.iter_rows(values_only=True)
    headers = next(rows, None)
    if not headers:
        return []
    keys = [str(header).strip() if header is not None else "" for header in headers]
    parsed_rows: list[tuple[int, dict[str, Any]]] = []
    for row_number, values in enumerate(rows, start=2):
        if all(value in (None, "") for value in values):
            continue
        parsed_rows.append((row_number, dict(zip(keys, values, strict=False))))
    return parsed_rows


async def _parse_upload(filename: str, content: bytes) -> list[tuple[int, dict[str, Any]]]:
    extension = filename.rsplit(".", 1)[-1].lower()
    parser = _parse_csv if extension == "csv" else _parse_excel
    return await asyncio.to_thread(parser, content)


async def _set_job_status(job_id: int, status: UploadJobStatus, errors: list[dict[str, Any]] | None = None) -> None:
    async with AsyncSessionLocal() as session:
        job = await session.get(UploadJob, job_id)
        if job is None:
            return
        job.status = status
        if errors is not None:
            job.error_report = json.dumps(errors[:1000])
        await session.commit()


@retry(
    retry=retry_if_exception_type(OperationalError),
    wait=wait_exponential(multiplier=0.2, min=0.2, max=2),
    stop=stop_after_attempt(3),
    reraise=True,
)
async def _insert_customer(payload: CustomerCreate) -> None:
    async with AsyncSessionLocal() as session:
        customer = Customer(**payload.model_dump())
        session.add(customer)
        await session.commit()


async def _process_one(row_number: int, payload: CustomerCreate) -> tuple[bool, dict[str, Any] | None]:
    async with AsyncSessionLocal() as session:
        existing = await session.scalar(select(Customer.id).where(Customer.email == payload.email))
    if existing is not None:
        return False, {"row": row_number, "email": payload.email, "error": "Duplicate customer email"}

    try:
        await _insert_customer(payload)
    except IntegrityError:
        return False, {"row": row_number, "email": payload.email, "error": "Duplicate customer email"}
    except SQLAlchemyError as exc:
        return False, {"row": row_number, "email": payload.email, "error": f"Database operation failed: {exc.__class__.__name__}"}
    return True, None


async def process_customer_upload(job_id: int, filename: str, content: bytes) -> None:
    await _set_job_status(job_id, UploadJobStatus.processing)
    successes = 0
    errors: list[dict[str, Any]] = []

    try:
        raw_rows = await _parse_upload(filename, content)
        seen_in_file: set[str] = set()
        valid_rows: list[tuple[int, CustomerCreate]] = []

        for row_number, row in raw_rows:
            payload, error = _normalize_row(row, row_number)
            if error is not None:
                errors.append(error)
                continue
            if payload is None:
                continue
            if payload.email in seen_in_file:
                errors.append({"row": row_number, "email": payload.email, "error": "Duplicate email in upload file"})
                continue
            seen_in_file.add(payload.email)
            valid_rows.append((row_number, payload))

        semaphore = asyncio.Semaphore(settings.upload_max_concurrency)

        async def guarded_process(row_number: int, payload: CustomerCreate) -> tuple[bool, dict[str, Any] | None]:
            async with semaphore:
                return await _process_one(row_number, payload)

        for start in range(0, len(valid_rows), settings.upload_batch_size):
            batch = valid_rows[start : start + settings.upload_batch_size]
            results = await asyncio.gather(*(guarded_process(row_number, payload) for row_number, payload in batch))
            for ok, error in results:
                if ok:
                    successes += 1
                elif error is not None:
                    errors.append(error)

            async with AsyncSessionLocal() as session:
                job = await session.get(UploadJob, job_id)
                if job is None:
                    return
                job.total_records = len(raw_rows)
                job.successful_records = successes
                job.failed_records = len(errors)
                job.error_report = json.dumps(errors[:1000])
                await session.commit()

        async with AsyncSessionLocal() as session:
            job = await session.get(UploadJob, job_id)
            if job is None:
                return
            job.status = UploadJobStatus.completed
            job.total_records = len(raw_rows)
            job.successful_records = successes
            job.failed_records = len(errors)
            job.error_report = json.dumps(errors[:1000])
            await session.commit()
    except Exception as exc:
        errors.append({"error": f"Upload processing failed: {exc.__class__.__name__}"})
        async with AsyncSessionLocal() as session:
            job = await session.get(UploadJob, job_id)
            if job is None:
                return
            job.status = UploadJobStatus.failed
            job.successful_records = successes
            job.failed_records = len(errors)
            job.error_report = json.dumps(errors[:1000])
            await session.commit()
