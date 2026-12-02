import asyncio
import csv
import io
import logging
import os
import re
from pathlib import Path
from typing import Any, BinaryIO
from uuid import UUID

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import HTTPException, UploadFile, status

from app.core.config import settings

logger = logging.getLogger(__name__)

ALLOWED_CSV_CONTENT_TYPES = {
    "text/csv",
    "application/csv",
    "application/vnd.ms-excel",
    "text/plain",
    "application/octet-stream",
}


def get_s3_client() -> Any:
    """Create a configured boto3 S3 client from application settings."""
    client_kwargs: dict[str, Any] = {"region_name": settings.AWS_REGION}
    if settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY:
        client_kwargs["aws_access_key_id"] = settings.AWS_ACCESS_KEY_ID
        client_kwargs["aws_secret_access_key"] = settings.AWS_SECRET_ACCESS_KEY
    if settings.S3_ENDPOINT_URL:
        client_kwargs["endpoint_url"] = settings.S3_ENDPOINT_URL
    return boto3.client("s3", **client_kwargs)


def build_s3_url(s3_key: str, *, bucket_name: str | None = None) -> str:
    """Construct the public or endpoint URL for an uploaded S3 object key."""
    target_bucket = bucket_name or settings.S3_BUCKET_NAME
    if settings.S3_PUBLIC_URL:
        return f"{settings.S3_PUBLIC_URL.rstrip('/')}/{s3_key}"
    if settings.S3_ENDPOINT_URL:
        return f"{settings.S3_ENDPOINT_URL.rstrip('/')}/{target_bucket}/{s3_key}"
    return f"https://{target_bucket}.s3.{settings.AWS_REGION}.amazonaws.com/{s3_key}"


async def upload_file_to_s3(
    file_obj: BinaryIO,
    s3_key: str,
    *,
    content_type: str = "application/octet-stream",
    bucket_name: str | None = None,
) -> str:
    """Upload a binary file stream to S3 asynchronously and return its object URL."""
    target_bucket = bucket_name or settings.S3_BUCKET_NAME
    if not target_bucket:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="S3_BUCKET_NAME is not configured.",
        )

    s3_client = get_s3_client()

    def _upload() -> None:
        file_obj.seek(0)
        s3_client.upload_fileobj(
            file_obj,
            target_bucket,
            s3_key,
            ExtraArgs={"ContentType": content_type},
        )

    try:
        await asyncio.to_thread(_upload)
    except (BotoCoreError, ClientError) as exc:
        logger.exception("Failed to upload file to S3 key=%s", s3_key)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to upload file to S3.",
        ) from exc

    return build_s3_url(s3_key, bucket_name=target_bucket)


async def delete_file_from_s3(s3_key: str, *, bucket_name: str | None = None) -> None:
    """Best-effort deletion of an S3 object (used for cleanup if DB persistence fails)."""
    target_bucket = bucket_name or settings.S3_BUCKET_NAME
    if not target_bucket:
        return
    try:
        s3_client = get_s3_client()
        await asyncio.to_thread(
            s3_client.delete_object,
            Bucket=target_bucket,
            Key=s3_key,
        )
    except Exception:
        logger.exception("Failed to clean up S3 object %s", s3_key)


async def check_and_upload_csv_to_s3(
    upload_file: UploadFile,
    account_id: UUID,
    bulk_action_id: UUID,
) -> tuple[str, str]:
    """Validate an uploaded CSV file (without counting total rows) and upload it to S3."""
    filename = Path(upload_file.filename or "").name
    if Path(filename).suffix.lower() != ".csv":
        raise HTTPException(
            status_code=422,
            detail="Uploaded file must have a .csv extension.",
        )

    content_type = (upload_file.content_type or "").split(";")[0].strip().lower()
    if content_type and content_type not in ALLOWED_CSV_CONTENT_TYPES:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported file content type '{upload_file.content_type}'. Expected a CSV file.",
        )

    file_obj = upload_file.file
    max_bytes = settings.MAX_CSV_FILE_SIZE_BYTES

    def _validate_csv() -> None:
        file_obj.seek(0, os.SEEK_END)
        file_size = file_obj.tell()
        if file_size == 0:
            raise HTTPException(status_code=422, detail="Uploaded CSV file is empty.")
        if file_size > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"CSV file size exceeds the maximum allowed limit of {max_bytes} bytes.",
            )

        file_obj.seek(0)
        text_stream = io.TextIOWrapper(file_obj, encoding="utf-8-sig", newline="")
        try:
            reader = csv.reader(text_stream)
            header = next(reader, None)
            if not header:
                raise HTTPException(status_code=422, detail="Uploaded CSV file has no header row.")

            normalized_headers = [col.strip() for col in header]
            if any(col == "" for col in normalized_headers):
                raise HTTPException(status_code=422, detail="CSV header contains empty column names.")
            if len(set(normalized_headers)) != len(normalized_headers):
                raise HTTPException(status_code=422, detail="CSV header contains duplicate column names.")

            # Short-circuit check for at least one non-empty row; full count runs in the background task.
            has_data_row = any(any(cell.strip() for cell in row) for row in reader)
            if not has_data_row:
                raise HTTPException(status_code=422, detail="Uploaded CSV file contains no data rows.")
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=422, detail="CSV file must be valid UTF-8 encoded text.") from exc
        except csv.Error as exc:
            raise HTTPException(status_code=422, detail=f"Malformed CSV file: {exc}") from exc
        finally:
            # Detach before GC so closing TextIOWrapper never closes the underlying SpooledTemporaryFile.
            text_stream.detach()
            file_obj.seek(0)

    await asyncio.to_thread(_validate_csv)

    safe_filename = re.sub(r"[^A-Za-z0-9._-]", "_", filename)
    s3_key = f"bulk-actions/{account_id}/{bulk_action_id}/{safe_filename}"
    s3_url = await upload_file_to_s3(file_obj, s3_key, content_type="text/csv")
    return s3_url, s3_key
