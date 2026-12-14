from typing import Any, Literal

from pydantic import BaseModel


RuleStatus = Literal[
    "SUPPORTED",
    "PROVISIONAL",
    "INSUFFICIENT_EVIDENCE",
    "NOT_SUPPORTED",
]


class HazardRuleAssessment(BaseModel):
    trail_id: str
    trail_name: str
    hazard_id: str
    assessment_timestamp: str
    forecast_date: str
    assessment_status: RuleStatus
    evaluated_rule_ids: list[str]
    rule_evaluations: list[dict[str, Any]]
    excluded_rules: list[dict[str, Any]]
    supporting_feature_observations: list[dict[str, Any]]
    supporting_evidence_references: list[dict[str, Any]]
    candidate_evidence_references: list[dict[str, Any]]
    excluded_evidence: list[dict[str, Any]]
    reliability_metadata: list[dict[str, Any]]
    missing_information: list[str]
    conflicts: list[dict[str, Any]]
    explanation: str
    limitations: list[str]
    is_occurrence_probability: bool


class HazardRuleEngineResponse(BaseModel):
    schema_version: str
    trail_id: str
    trail_name: str
    assessment_timestamp: str
    forecast_date: str
    assessment_scope: str
    hazard_assessments: list[HazardRuleAssessment]
    rule_counts_by_status: dict[str, int]
    rejected_feature_observations: list[dict[str, str]]
    data_sources: dict[str, Any]
    limitations: list[str]
