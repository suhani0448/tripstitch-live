from typing import Any
from pydantic import BaseModel, ConfigDict, Field
from app.models.ticket import ExtractedLeg


class CreateTripRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(..., min_length=1, max_length=120)


class PreviewLegItem(BaseModel):
    leg: ExtractedLeg
    leg_fingerprint: str | None = None
    is_duplicate: bool = False


class ParsePreviewResponse(BaseModel):
    legs: list[PreviewLegItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    redaction_counts: dict[str, int] = Field(default_factory=dict)
    cache_hit: bool = False
    file_sha256: str | None = None


class ConfirmLegsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trip_id: str = Field(..., min_length=1)
    legs: list[ExtractedLeg] = Field(..., min_length=1, max_length=20)


class ConfirmLegsResponse(BaseModel):
    trip_id: str
    saved_count: int
    overall_status: str = "GREEN"
    legs: list[dict[str, Any]]
    evaluation: dict[str, Any] | None = None


class InjectDelayRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    trip_id: str = Field(..., min_length=1)
    leg_id: str | None = Field(
        default=None,
        description="Optional leg UUID; defaults to Leg 1 of the trip for one-click demos.",
    )
    delay_minutes: int = Field(default=135, ge=0, le=720)
    reason: str = Field(
        default="Simulated dense winter fog delay",
        min_length=1,
        max_length=200,
    )


class ResetSimulatorRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    trip_id: str = Field(..., min_length=1)


class ApplyBackupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    option_id: str = Field(..., min_length=1, max_length=40)
    plan_id: str | None = Field(default=None, min_length=1, max_length=80)


class ReportLegDelayRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    delay_minutes: int = Field(..., ge=0, le=720)
    reason: str = Field(
        default="Gate / platform announcement",
        min_length=1,
        max_length=120,
    )
