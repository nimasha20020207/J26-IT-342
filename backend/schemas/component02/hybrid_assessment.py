from typing import Any, Literal

from pydantic import BaseModel

from schemas.component02.uncertainty_assessment import UncertaintyAssessment


HybridAssessmentStatus = Literal[
    "ASSESSMENT_ELIGIBLE",
    "PROVISIONAL",
    "INSUFFICIENT_EVIDENCE",
    "NOT_SUPPORTED",
    "CONFLICTING_EVIDENCE",
]

RuleEngineStatus = Literal[
    "SUPPORTED",
    "PROVISIONAL",
    "INSUFFICIENT_EVIDENCE",
    "NOT_SUPPORTED",
]

PredictionStatus = Literal["ELIGIBLE", "NOT_ELIGIBLE", "NOT_SUPPORTED"]


class OrchestrationStageResult(BaseModel):
    stage: str
    status: Literal["complete", "partial", "blocked"]
    output: dict[str, Any]
    explanation: str


class PredictionRequirement(BaseModel):
    requirement: str
    status: Literal["met", "not_established", "not_applicable"]
    explanation: str


class PredictionEligibility(BaseModel):
    eligible: bool
    status: PredictionStatus
    requirements: list[PredictionRequirement]
    reasons: list[str]
    occurrence_probability_produced: bool


class HybridHazardAssessment(BaseModel):
    trail_id: str
    trail_name: str
    hazard_id: str
    hazard_name: str
    assessment_timestamp: str
    forecast_date: str
    assessment_status: HybridAssessmentStatus
    assessment_eligible: bool
    selected_evidence_strategy: str
    rule_engine_status: RuleEngineStatus
    environmental_observations: list[dict[str, Any]]
    terrain_observations: list[dict[str, Any]]
    social_evidence_references: dict[str, list[dict[str, Any]]]
    evidence_reliability_metadata: list[dict[str, Any]]
    rule_evaluation_results: dict[str, Any]
    knowledge_base_relationship_references: list[dict[str, Any]]
    selected_sources: list[str]
    excluded_sources: list[dict[str, Any]]
    missing_inputs: list[dict[str, Any]]
    conflicting_evidence: list[dict[str, Any]]
    prediction_eligibility: PredictionEligibility
    uncertainty_assessment: UncertaintyAssessment
    stages: list[OrchestrationStageResult]
    explanation: str
    limitations: list[str]
    is_occurrence_probability: bool


class HybridAssessmentResponse(BaseModel):
    schema_version: str
    trail_id: str
    trail_name: str
    assessment_timestamp: str
    forecast_date: str
    hazard_assessments: list[HybridHazardAssessment]
    assessment_status_counts: dict[str, int]
    prediction_eligibility_counts: dict[str, int]
    data_sources: dict[str, Any]
    limitations: list[str]
