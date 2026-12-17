"""Structured output the LLM must return. Validated with Pydantic; anything else is rejected."""

from typing import Literal

from pydantic import BaseModel, Field

Ref = str  # e.g. "TXN:T-000123", "POL:45"


class Finding(BaseModel):
    statement: str = Field(max_length=600, description="One factual observation. Use only numbers present in the cited evidence.")
    refs: list[Ref] = Field(min_length=1, max_length=8, description="Evidence references supporting the statement")
    quote: str | None = Field(None, max_length=400, description="Verbatim excerpt when citing a POL: or EVD: passage")


class RiskIndicatorItem(BaseModel):
    indicator: str = Field(max_length=300)
    refs: list[Ref] = Field(min_length=1, max_length=8)


class PolicyReference(BaseModel):
    ref: Ref = Field(description="A POL: reference")
    relevance: str = Field(max_length=300)
    quote: str = Field(max_length=400, description="Verbatim excerpt from the cited policy passage")


class Recommendation(BaseModel):
    suggested_action: Literal["approve", "request_information", "escalate"]
    suggested_outcome: Literal["no_further_action", "enhanced_monitoring", "internal_referral"] | None = None
    rationale: str = Field(max_length=1000)
    refs: list[Ref] = Field(default_factory=list, max_length=10)


class InvestigationReport(BaseModel):
    summary: str = Field(max_length=1500)
    findings: list[Finding] = Field(max_length=10)
    risk_indicators: list[RiskIndicatorItem] = Field(default_factory=list, max_length=10)
    policy_references: list[PolicyReference] = Field(default_factory=list, max_length=8)
    missing_information: list[str] = Field(default_factory=list, max_length=8)
    suggested_next_steps: list[str] = Field(default_factory=list, max_length=8)
    reviewer_recommendation: Recommendation
