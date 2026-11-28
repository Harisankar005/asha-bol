"""Pydantic data models for ASHA Bol API schemas."""
from pydantic import BaseModel, Field


class ExtractRequest(BaseModel):
    transcript: str = Field(..., min_length=1, description="Raw spoken or edited transcript text")
    language: str = Field("hi-IN", description="Language code: hi-IN, ml-IN, ta-IN, en-IN")

class VisitRecordBase(BaseModel):
    beneficiary_name: str = Field("", description="Beneficiary name or empty if not provided")
    beneficiary_type: str = Field("other", description="pregnant woman | newborn | child | other")
    visit_type: str | None = Field(None, description="ANC, PNC, Routine, etc.")
    pregnancy_months: int | None = Field(None, ge=1, le=10)
    bp_systolic: int | None = Field(None, ge=50, le=300)
    bp_diastolic: int | None = Field(None, ge=30, le=200)
    hemoglobin: float | None = Field(None, ge=1.0, le=25.0)
    symptoms: list[str] = Field(default_factory=list)
    actions_taken: list[str] = Field(default_factory=list)
    next_visit_date: str | None = None
    raw_transcript: str = ""
    language: str = "hi-IN"
    danger_flags: list[str] = Field(default_factory=list)
    danger_reasons: list[str] = Field(default_factory=list)

class SaveVisitRequest(VisitRecordBase):
    consent_given: bool = Field(..., description="Explicit consent obtained from beneficiary")
    confirmed: bool = Field(..., description="Explicit confirmation by frontline health worker")

class ExtractResponse(BaseModel):
    extracted: VisitRecordBase
    danger_flags: list[str]
    danger_reasons: list[str]
    engine: str
    deidentified: bool
    disclaimer: str
