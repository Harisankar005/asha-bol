"""Pydantic data models for ASHA Bol API schemas."""
from typing import List, Optional, Any
from pydantic import BaseModel, Field

class ExtractRequest(BaseModel):
    transcript: str = Field(..., min_length=1, description="Raw spoken or edited transcript text")
    language: str = Field("hi-IN", description="Language code: hi-IN, ml-IN, ta-IN, en-IN")

class VisitRecordBase(BaseModel):
    beneficiary_name: str = Field("", description="Beneficiary name or empty if not provided")
    beneficiary_type: str = Field("other", description="pregnant woman | newborn | child | other")
    visit_type: Optional[str] = Field(None, description="ANC, PNC, Routine, etc.")
    pregnancy_months: Optional[int] = Field(None, ge=1, le=10)
    bp_systolic: Optional[int] = Field(None, ge=50, le=300)
    bp_diastolic: Optional[int] = Field(None, ge=30, le=200)
    hemoglobin: Optional[float] = Field(None, ge=1.0, le=25.0)
    symptoms: List[str] = Field(default_factory=list)
    actions_taken: List[str] = Field(default_factory=list)
    next_visit_date: Optional[str] = None
    raw_transcript: str = ""
    language: str = "hi-IN"
    danger_flags: List[str] = Field(default_factory=list)
    danger_reasons: List[str] = Field(default_factory=list)

class SaveVisitRequest(VisitRecordBase):
    consent_given: bool = Field(..., description="Explicit consent obtained from beneficiary")
    confirmed: bool = Field(..., description="Explicit confirmation by frontline health worker")

class ExtractResponse(BaseModel):
    extracted: VisitRecordBase
    danger_flags: List[str]
    danger_reasons: List[str]
    engine: str
    deidentified: bool
    disclaimer: str
