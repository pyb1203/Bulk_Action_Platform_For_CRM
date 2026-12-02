import json
import logging
import uuid
from uuid import UUID

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from pydantic import ValidationError

from app.core.database import db_crud
from app.core.utils import check_and_upload_csv_to_s3, delete_file_from_s3
from app.dependencies import verify_active_account
from app.models.bulk_action import (
    ActionType,
    BulkAction,
    BulkActionDataSource,
    BulkActionStatus,
    EntityType,
)
from app.schemas.bulk_action import BulkActionCreate, BulkActionResponse
from app.tasks.bulk_action_tasks import process_bulk_action

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/bulk-actions", tags=["Bulk Actions"])


@router.post("/create", response_model=BulkActionResponse, status_code=status.HTTP_201_CREATED)
async def create_bulk_action(
    account_id: UUID = Form(...),
    entity_type: EntityType = Form(...),
    action_type: ActionType = Form(ActionType.BULK_UPDATE),
    data_source: BulkActionDataSource = Form(...),
    payload: str | None = Form(
        default=None,
        description="JSON object string. Required for 'api_request'; optional for 'csv_upload'.",
    ),
    filter_data: str | None = Form(
        default=None,
        description="JSON object string. Required for 'api_request'; optional for 'csv_upload'.",
    ),
    deduplicate_by: str | None = Form(default=None),
    scheduled_at: str | None = Form(
        default=None,
        description="Optional ISO-8601 timezone-aware future datetime (e.g. '2026-12-01T18:00:00Z').",
    ),
    file: UploadFile | None = File(default=None),
) -> BulkAction:
    """Create a bulk action from either an API request payload/filter_data or an uploaded CSV file."""
    upload_file = file if (file is not None and file.filename and file.filename.strip()) else None

    try:
        action_data = BulkActionCreate.model_validate(
            {
                "account_id": account_id,
                "entity_type": entity_type,
                "action_type": action_type,
                "data_source": data_source,
                "payload": payload,
                "filter_data": filter_data,
                "deduplicate_by": deduplicate_by,
                "scheduled_at": scheduled_at,
            }
        )
    except ValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail=json.loads(exc.json()),
        ) from exc

    if action_data.data_source == BulkActionDataSource.API_REQUEST and upload_file is not None:
        raise HTTPException(
            status_code=422,
            detail="A CSV file must not be uploaded when data_source is 'api_request'.",
        )
    if action_data.data_source == BulkActionDataSource.CSV_UPLOAD and upload_file is None:
        raise HTTPException(
            status_code=422,
            detail="A CSV file is required when data_source is 'csv_upload'.",
        )

    await verify_active_account(action_data.account_id)

    bulk_action_id = uuid.uuid4()
    s3_url: str | None = None
    s3_key: str | None = None
    if action_data.data_source == BulkActionDataSource.CSV_UPLOAD and upload_file is not None:
        s3_url, s3_key = await check_and_upload_csv_to_s3(
            upload_file,
            action_data.account_id,
            bulk_action_id,
        )

    initial_status = (
        BulkActionStatus.SCHEDULED if action_data.scheduled_at else BulkActionStatus.QUEUED
    )
    bulk_action = BulkAction(
        id=bulk_action_id,
        account_id=action_data.account_id,
        entity_type=action_data.entity_type,
        action_type=action_data.action_type,
        status=initial_status,
        data_source=action_data.data_source,
        payload=action_data.payload,
        filter_criteria=action_data.filter_data,
        s3_url=s3_url,
        deduplicate_by=action_data.deduplicate_by,
        total_count=0,
        scheduled_at=action_data.scheduled_at,
    )

    try:
        bulk_action = await db_crud.create(bulk_action)
    except Exception:
        if s3_key is not None:
            await delete_file_from_s3(s3_key)
        raise

    if bulk_action.scheduled_at is None:
        try:
            await process_bulk_action.kiq(str(bulk_action.id))
        except Exception as exc:
            logger.exception("Failed to enqueue Taskiq task for bulk_action %s", bulk_action.id)
            await db_crud.update_by_id(
                BulkAction,
                bulk_action.id,
                status=BulkActionStatus.FAILED,
                error_summary=f"Failed to enqueue background task: {exc}",
            )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Bulk action saved, but failed to trigger background task.",
            ) from exc

    return bulk_action
