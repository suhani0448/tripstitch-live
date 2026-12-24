import re
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
DraftTone = Literal["grounded_policy_request", "neutral_inquiry", "late_checkin_notice"]


class BookingHandOff(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    primary_label: str = Field(..., min_length=1, max_length=80)
    primary_url: str = Field(..., min_length=8, max_length=400)
    manage_booking_label: str | None = Field(default=None, max_length=80)
    manage_booking_url: str | None = Field(default=None, max_length=400)
    handoff_note: str | None = Field(default=None, max_length=300)
    route_label: str = Field(..., min_length=3, max_length=60)
    travel_date: str = Field(..., min_length=4, max_length=32)
    departure_display: str = Field(..., min_length=4, max_length=40)
    quick_copy_text: str = Field(..., min_length=4, max_length=200)


class PolicyCitation(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    operator_name: str = Field(..., min_length=1, max_length=80)
    mode: str = Field(..., min_length=1, max_length=20)
    policy_category: str = Field(..., min_length=1, max_length=40)
    similarity: float = Field(..., ge=0.0, le=1.0)
    excerpt: str = Field(..., min_length=1, max_length=600)


class BackupOption(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    option_id: str = Field(..., min_length=1, max_length=40)
    mode: str = Field(..., min_length=1, max_length=20)
    carrier_name: str = Field(..., min_length=1, max_length=80)
    service_number: str = Field(..., min_length=1, max_length=40)
    origin_code: str = Field(..., min_length=2, max_length=20)
    destination_code: str = Field(..., min_length=2, max_length=20)
    departure_local: str = Field(..., min_length=10, max_length=32)
    arrival_local: str = Field(..., min_length=10, max_length=32)
    catch_buffer_mins: int | None = Field(default=None, ge=0)
    estimated_extra_cost_inr: int | None = Field(default=None, ge=0)
    downstream_note: str = Field(..., min_length=1, max_length=300)
    is_catalog_verified: bool = True
    booking_handoff: BookingHandOff | None = None


class EmailDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    target_leg_service: str = Field(..., min_length=1, max_length=40)
    recipient_name: str = Field(..., min_length=1, max_length=100)
    recipient_email: str | None = Field(default=None, max_length=120)
    subject: str = Field(..., min_length=5, max_length=180)
    body: str = Field(..., min_length=20, max_length=3000)
    draft_type: DraftTone
    grounded_in_policy: bool
    cited_policy: str | None = Field(default=None, max_length=200)
    required_user_placeholders: list[str] = Field(
        default_factory=lambda: ["[INSERT YOUR PNR HERE]", "[INSERT PASSENGER NAME]"]
    )

    @field_validator("recipient_email", mode="before")
    @classmethod
    def _clean_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip().lower()
        if not cleaned or not EMAIL_RE.match(cleaned):
            return None
        return cleaned


class RecoveryPlanOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    impact_summary: str = Field(..., min_length=10, max_length=800)
    recommended_action: str = Field(..., min_length=10, max_length=500)
    backup_options: list[BackupOption] = Field(default_factory=list)
    email_drafts: list[EmailDraft] = Field(default_factory=list)
    policy_citations: list[PolicyCitation] = Field(default_factory=list)
    fallback_warnings: list[str] = Field(default_factory=list)