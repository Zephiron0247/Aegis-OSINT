"""
scoring/models.py
Data shapes used across the whole app.
"""

from enum import Enum
from typing import List, Optional, Dict
from pydantic import BaseModel


class ConfidenceLevel(str, Enum):
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


class SourceTier(str, Enum):
    PRIMARY = "Primary"
    SECONDARY = "Secondary"
    TERTIARY = "Tertiary"


class Pillar(str, Enum):
    LEADERSHIP = "Leadership & Founders"
    FUNDING = "Funding & Financials"
    LEGAL = "Legal & Controversies"
    MARKET = "Market Position"
    NEWS = "Recent News"


class Source(BaseModel):
    url: str
    title: str
    snippet: str
    published_date: Optional[str] = None
    tier: SourceTier = SourceTier.TERTIARY


class ConfidenceExplanation(BaseModel):
    independent_source_count: int
    primary_count: int
    secondary_count: int
    tertiary_count: int
    duplicates_filtered: int
    score: int
    plain_text: str


class Claim(BaseModel):
    text: str
    pillar: Pillar
    sources: List[Source]
    confidence: ConfidenceLevel
    explanation: ConfidenceExplanation
    is_dated: bool = False


class TraceStep(BaseModel):
    step_number: int
    step_type: str
    description: str
    detail: Optional[str] = None


class PillarSummary(BaseModel):
    pillar: Pillar
    key_finding: str          # NEW: one crisp sentence for the quick-scan card
    summary: str              # kept for backward compat (same as key_finding now)
    claims: List[Claim]


class InvestigationRequest(BaseModel):
    query: str


class InvestigationReport(BaseModel):
    query: str
    overview: str
    pillar_summaries: List[PillarSummary]
    risk_flags: List[str]
    trace: List[TraceStep]
    overall_confidence: ConfidenceLevel
    company_profile: CompanyProfile


class MethodologyResponse(BaseModel):
    how_claims_are_extracted: str
    how_sources_are_tiered: str
    how_confidence_is_scored: str
    confidence_level_meanings: Dict[str, str]

class CompanyProfile(BaseModel):
    official_website: Optional[str] = None
    headquarters: Optional[str] = None
    contact: Optional[str] = None
    founded_year: Optional[str] = None
    description: Optional[str] = None
    source_url: Optional[str] = None