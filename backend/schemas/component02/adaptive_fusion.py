from typing import Any, Literal

from pydantic import BaseModel


FusionStrategy = Literal[
    "environmental_only",
    "terrain_environment",
    "social_only",
    "environmental_social",
    "evidence_insufficient",
]

AssessmentStatus = Literal[
    "SUPPORTED",
    "PROVISIONAL",
    "INSUFFICIENT_EVIDENCE",
    "NOT_SUPPORTED",
]


class AdaptiveHazardAssessment(BaseModel):
    trail_id: str
    trail_name: str
    hazard_id: str
    assessment_timestamp: str
    forecast_date: str
    configured_fusion_strategy: FusionStrategy
    selected_fusion_strategy: FusionStrategy
    eligible_sources: list[str]
    required_sources: list[str]
    optional_sources: list[str]
    feature_dependencies: list[dict[str, Any]]
    minimum_evidence_requirements: dict[str, Any]
    evidence_reliability_requirements: dict[str, Any]
    temporal_relevance_requirement: str
    geographic_relevance_requirement: str
    applicable_rule_statuses: list[AssessmentStatus]
    selected_evidence_sources: list[str]
    excluded_sources: list[dict[str, Any]]
    excluded_evidence: list[dict[str, Any]]
    available_features: list[dict[str, Any]]
    missing_features: list[dict[str, Any]]
    rule_engine_status: AssessmentStatus
    assessment_status: AssessmentStatus
    evidence_reliability_metadata: list[dict[str, Any]]
    source_contributions: list[dict[str, Any]]
    conflicts: list[dict[str, Any]]
    assessment_eligible: bool
    eligibility_reasons: list[str]
    explanation: str
    limitations: list[str]
    is_occurrence_probability: bool


class AdaptiveFusionResponse(BaseModel):
    schema_version: str
    trail_id: str
    trail_name: str
    assessment_timestamp: str
    forecast_date: str
    assessment_scope: str
    hazard_assessments: list[AdaptiveHazardAssessment]
    configured_strategy_counts: dict[str, int]
    selected_strategy_counts: dict[str, int]
    data_sources: dict[str, Any]
    limitations: list[str]
