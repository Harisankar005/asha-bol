"""Pydantic data models for ASHA Bol API schemas with strict input validation."""
import re
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.config import get_app_now

MAX_TRANSCRIPT_LENGTH = 5000
MAX_REQUEST_BODY_BYTES = 65536  # 64 KB

_CONTROL_CHAR_RE = re.compile(r"[\x01-\x08\x0b\x0c\x0e-\x1f\x7f\u200b\ufeff]")


def _clean_text_field(val: str) -> str:
    if "\x00" in val:
        raise ValueError("Null bytes are not permitted in text fields.")
    return _CONTROL_CHAR_RE.sub("", val).strip()


class ExtractRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transcript: str = Field(
        ...,
        min_length=1,
        max_length=MAX_TRANSCRIPT_LENGTH,
        description="Raw spoken or edited transcript text",
    )
    language: str = Field(
        "hi-IN",
        max_length=20,
        description="Language code: hi-IN, ml-IN, ta-IN, en-IN",
    )

    @field_validator("transcript")
    @classmethod
    def validate_transcript(cls, v: str) -> str:
        cleaned = _clean_text_field(v)
        if not cleaned:
            raise ValueError("Transcript text cannot be empty or whitespace only.")
        return cleaned

    @field_validator("language")
    @classmethod
    def validate_language(cls, v: str) -> str:
        return _clean_text_field(v) or "hi-IN"


class VisitRecordBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    beneficiary_name: str = Field("", max_length=200, description="Beneficiary name or empty if not provided")
    beneficiary_type: Literal["pregnant woman", "newborn", "child", "other"] = Field(
        "other", description="pregnant woman | newborn | child | other"
    )
    visit_type: str | None = Field(None, max_length=200, description="ANC, PNC, Routine, etc.")
    pregnancy_months: int | None = Field(None, ge=1, le=10)
    bp_systolic: int | None = Field(None, ge=50, le=260)
    bp_diastolic: int | None = Field(None, ge=30, le=160)
    hemoglobin: float | None = Field(None, ge=1.5, le=22.0)
    symptoms: list[str] = Field(default_factory=list)
    actions_taken: list[str] = Field(default_factory=list)
    next_visit_date: str | None = None
    raw_transcript: str = Field("", max_length=MAX_TRANSCRIPT_LENGTH)
    language: str = Field("hi-IN", max_length=20)
    danger_flags: list[str] = Field(default_factory=list)
    danger_reasons: list[str] = Field(default_factory=list)

    @field_validator("beneficiary_name", "raw_transcript", "language")
    @classmethod
    def clean_strings(cls, v: str) -> str:
        return _clean_text_field(v)

    @field_validator("visit_type")
    @classmethod
    def clean_optional_visit_type(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return _clean_text_field(v)

    @field_validator("symptoms", "actions_taken", "danger_flags", "danger_reasons")
    @classmethod
    def clean_string_lists(cls, items: list[str]) -> list[str]:
        return [_clean_text_field(item)[:300] for item in items if _clean_text_field(item)]

    @field_validator("next_visit_date")
    @classmethod
    def validate_next_visit_date(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = _clean_text_field(v)
        if not cleaned:
            return None
        try:
            parsed = date.fromisoformat(cleaned)
        except ValueError as exc:
            raise ValueError(
                f"Invalid next_visit_date '{cleaned}'. Expected valid calendar date in YYYY-MM-DD format."
            ) from exc

        today_local = get_app_now().date()
        min_date = today_local - timedelta(days=365)
        max_date = today_local + timedelta(days=730)
        if parsed < min_date or parsed > max_date:
            raise ValueError(
                f"next_visit_date '{cleaned}' is out of allowed range ({min_date.isoformat()} to {max_date.isoformat()})."
            )
        return cleaned

    @model_validator(mode="after")
    def validate_bp_relationship(self) -> "VisitRecordBase":
        if (
            self.bp_systolic is not None
            and self.bp_diastolic is not None
            and self.bp_systolic <= self.bp_diastolic
        ):
            raise ValueError(
                f"Systolic BP ({self.bp_systolic}) must be greater than Diastolic BP ({self.bp_diastolic})."
            )
        return self


class SaveVisitRequest(VisitRecordBase):
    consent_given: bool = Field(..., description="Explicit consent obtained from beneficiary")
    confirmed: bool = Field(..., description="Explicit confirmation by frontline health worker")
    idempotency_key: str | None = Field(None, max_length=128, description="Optional client key to prevent double-submit")


class DangerDetail(BaseModel):
    rule_id: str
    flag: str
    reason: str
    trigger: str


class ExtractResponse(BaseModel):
    extracted: VisitRecordBase
    danger_flags: list[str]
    danger_reasons: list[str]
    danger_details: list[DangerDetail] = Field(default_factory=list)
    plausibility_warnings: list[str] = Field(default_factory=list)
    engine: str
    deidentified: bool
    fallback_notice: str | None = None
    disclaimer: str
