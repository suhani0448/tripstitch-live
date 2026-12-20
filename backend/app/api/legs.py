from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from app.core.auth import AuthenticatedUser, get_current_user
from app.models.api_schemas import (
    ConfirmLegsRequest,
    ConfirmLegsResponse,
    ParsePreviewResponse,
    PreviewLegItem,
)
from app.models.ticket import TicketExtractionResult
from app.services.cache import get_cached_parse_preview, set_cached_parse_preview
from app.services.fingerprint import compute_leg_fingerprint
from app.services.llm_client import LLMClientError
from app.services.pdf_extractor import TicketValidationError, extract_pdf_in_memory
from app.services.ticket_parser import TicketParsingError, parse_raw_text
from app.services.trip_repository import (
    find_existing_fingerprints,
    recalculate_and_persist_trip,
    upsert_trip_leg,
)

router = APIRouter(prefix="/legs", tags=["Legs"])


@router.post("/parse-preview", response_model=ParsePreviewResponse)
async def parse_preview_endpoint(
    file: UploadFile | None = File(default=None),
    raw_text: str | None = Form(default=None),
    trip_id: str | None = Form(default=None),
    user: AuthenticatedUser = Depends(get_current_user),
) -> ParsePreviewResponse:
    """
    Parse an uploaded ticket PDF or pasted confirmation text in memory WITHOUT saving.
    Strips PII, checks Redis file-hash cache, and flags duplicate legs before human approval.
    """
    if file is None and (raw_text is None or not raw_text.strip()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either a PDF 'file' upload or 'raw_text' confirmation content.",
        )

    cache_hit = False
    file_sha256: str | None = None
    redaction_counts: dict[str, int] = {}

    if file is not None:
        file_bytes = await file.read()
        try:
            doc = extract_pdf_in_memory(file_bytes)
        except TicketValidationError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

        file_sha256 = doc.file_sha256
        cached = get_cached_parse_preview(user.id, file_sha256)

        if cached is not None:
            extraction = TicketExtractionResult.model_validate(cached["extraction"])
            redaction_counts = cached.get("redaction_counts", {})
            cache_hit = True
        else:
            try:
                preview = parse_raw_text(doc.raw_text, file_sha256=file_sha256)
            except TicketParsingError as exc:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=str(exc),
                ) from exc
            except LLMClientError as exc:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=f"AI extraction service error: {exc}",
                ) from exc

            extraction = preview.extraction
            redaction_counts = preview.redaction.redaction_counts
            set_cached_parse_preview(
                user.id,
                file_sha256,
                {
                    "extraction": extraction.model_dump(),
                    "redaction_counts": redaction_counts,
                },
            )
    else:
        try:
            preview = parse_raw_text(raw_text or "")
        except TicketParsingError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc
        except LLMClientError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"AI extraction service error: {exc}",
            ) from exc

        extraction = preview.extraction
        redaction_counts = preview.redaction.redaction_counts

    preview_items: list[PreviewLegItem] = []
    if trip_id and extraction.legs:
        candidate_fps = [
            compute_leg_fingerprint(
                user_id=user.id,
                trip_id=trip_id,
                mode=leg.mode,
                service_number=leg.service_number,
                origin_code=leg.origin_code,
                departure_local=leg.departure_local,
            )
            for leg in extraction.legs
        ]
        existing_fps = find_existing_fingerprints(user_id=user.id, trip_id=trip_id, fingerprints=candidate_fps)
        for leg, fp in zip(extraction.legs, candidate_fps):
            preview_items.append(
                PreviewLegItem(
                    leg=leg,
                    leg_fingerprint=fp,
                    is_duplicate=(fp in existing_fps),
                )
            )
    else:
        for leg in extraction.legs:
            preview_items.append(PreviewLegItem(leg=leg))

    return ParsePreviewResponse(
        legs=preview_items,
        warnings=extraction.warnings,
        redaction_counts=redaction_counts,
        cache_hit=cache_hit,
        file_sha256=file_sha256,
    )


@router.post("/confirm", response_model=ConfirmLegsResponse)
def confirm_legs_endpoint(
    payload: ConfirmLegsRequest,
    user: AuthenticatedUser = Depends(get_current_user),
) -> ConfirmLegsResponse:
    """
    Human-in-the-loop Checkpoint 1: Save user-verified leg(s) via idempotent UPSERT,
    then run the UTC Domino Buffer Engine once across the entire stitched itinerary.
    """
    try:
        for leg in payload.legs:
            upsert_trip_leg(
                user_id=user.id,
                trip_id=payload.trip_id,
                leg=leg,
                recalculate=False,
            )
        updated_trip = recalculate_and_persist_trip(
            user_id=user.id,
            trip_id=payload.trip_id,
        )
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    return ConfirmLegsResponse(
        trip_id=payload.trip_id,
        saved_count=len(payload.legs),
        overall_status=updated_trip["overall_status"],
        legs=updated_trip["legs"],
        evaluation=updated_trip.get("evaluation"),
    )
