"""V1 API routes for URL metadata operations."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from app.api.v1.schemas import (
    AcceptedResponse,
    ErrorResponse,
    MetadataRequest,
    MetadataResponse,
)
from app.core.exceptions import URLValidationError
from app.core.logging import get_logger
from app.dependencies import get_metadata_service, get_task_queue
from app.services.metadata_service import MetadataService
from app.workers.base import TaskQueueProtocol

logger = get_logger(__name__)

router = APIRouter(prefix="/api/v1/metadata", tags=["metadata"])


@router.post(
    "",
    response_model=MetadataResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
    summary="Fetch and store metadata for a URL",
    description=(
        "Immediately fetches headers, cookies, and page source for the "
        "given URL, stores the result in MongoDB, and returns the full record."
    ),
)
async def create_metadata(
    body: MetadataRequest,
    service: MetadataService = Depends(get_metadata_service),
) -> MetadataResponse:
    raw_url = str(body.url)
    metadata = await service.create_metadata(raw_url)
    return MetadataResponse(**metadata.model_dump(mode="json"))


@router.get(
    "",
    response_model=MetadataResponse,
    responses={
        202: {"model": AcceptedResponse},
        400: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
    summary="Retrieve metadata for a URL",
    description=(
        "Returns stored metadata if available (200). "
        "If the URL has not been fetched yet, enqueues a background "
        "fetch and returns 202 Accepted."
    ),
)
async def get_metadata(
    url: str,
    service: MetadataService = Depends(get_metadata_service),
    task_queue: TaskQueueProtocol = Depends(get_task_queue),
) -> MetadataResponse | JSONResponse:
    try:
        normalized = service.normalize(url)
    except URLValidationError as exc:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"detail": exc.message},
        )

    metadata = await service.get_metadata(url)

    if metadata is not None:
        return MetadataResponse(**metadata.model_dump(mode="json"))

    await task_queue.enqueue(normalized)
    return JSONResponse(
        status_code=status.HTTP_202_ACCEPTED,
        content=AcceptedResponse(url=url, normalized_url=normalized).model_dump(),
    )
