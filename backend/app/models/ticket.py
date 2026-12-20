from datetime import datetime
import re
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TravelMode = Literal["train", "flight", "bus", "hotel"]
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
REDACTED_MARKERS = ("[REDACTED_", "NOT SPECIFIED", "N/A", "NONE", "NULL", "UNKNOWN")


def _normalize_local_iso(value: str) -> str:
    """Validate and normalize local timestamps to 'YYYY-MM-DDTHH:MM' (Python 3.10 safe)."""
    cleaned = value.strip().replace(" ", "T")
    # Strip trailing timezone designators if the LLM appended them despite instructions
    cleaned = re.sub(r"(?:Z|[+-]\d{2}:\d{2})$", "", cleaned, flags=re.IGNORECASE)
    try:
        parsed = datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError(
            f"Invalid local datetime '{value}'. Expected YYYY-MM-DDTHH:MM."
        ) from exc
    return parsed.strftime("%Y-%m-%dT%H:%M")


class ExtractedLeg(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    mode: TravelMode
    carrier_name: str = Field(..., min_length=1, max_length=80)
    service_number: str = Field(..., min_length=1, max_length=40)
    origin_code: str = Field(..., min_length=2, max_length=20)
    destination_code: str = Field(..., min_length=2, max_length=20)
    departure_local: str = Field(
        ..., description="Local departure (or hotel late check-in cutoff) in YYYY-MM-DDTHH:MM"
    )
    arrival_local: str = Field(
        ..., description="Local arrival (or hotel check-out) in YYYY-MM-DDTHH:MM"
    )
    timezone: str = Field(default="Asia/Kolkata", min_length=3, max_length=50)
    fare_tier: str | None = Field(default=None, max_length=80)
    support_email: str | None = Field(default=None, max_length=120)
    checkin_cutoff_mins: int | None = Field(default=None, ge=0, le=360)

    @field_validator("service_number", "origin_code", "destination_code")
    @classmethod
    def _uppercase_codes(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("departure_local", "arrival_local")
    @classmethod
    def _validate_timestamps(cls, value: str) -> str:
        return _normalize_local_iso(value)

    @field_validator("fare_tier", mode="before")
    @classmethod
    def _clean_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        if not cleaned or any(marker in cleaned.upper() for marker in REDACTED_MARKERS):
            return None
        return cleaned[:80]

    @field_validator("support_email", mode="before")
    @classmethod
    def _validate_support_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip().lower()
        if not cleaned or any(marker in cleaned.upper() for marker in REDACTED_MARKERS):
            return None
        if not EMAIL_RE.match(cleaned):
            return None
        return cleaned

    @model_validator(mode="after")
    def _check_chronology(self) -> "ExtractedLeg":
        dep = datetime.fromisoformat(self.departure_local)
        arr = datetime.fromisoformat(self.arrival_local)
        if arr <= dep:
            raise ValueError(
                f"arrival_local ({self.arrival_local}) must be after departure_local ({self.departure_local})."
            )
        return self


class TicketExtractionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    legs: list[ExtractedLeg] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _sort_legs_chronologically(self) -> "TicketExtractionResult":
        self.legs.sort(key=lambda leg: leg.departure_local)
        return self
