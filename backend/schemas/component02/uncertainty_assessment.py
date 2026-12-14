from typing import Any, Literal

from pydantic import BaseModel


UncertaintyDimensionName = Literal[
    "evidence",
    "temporal",
    "geographic",
    "features",
    "relationships",
    "model",
]


class UncertaintyDimensionAssessment(BaseModel):
    dimension: UncertaintyDimensionName
    uncertainty_status: str
    supporting_metadata: dict[str, Any]
    missing_information: list[str]
    reason: str
    effect_on_assessment_eligibility: str
    recommended_data_improvement: str


class OverallUncertaintySummary(BaseModel):
    summary: str
    dimensions_limiting_assessment_eligibility: list[UncertaintyDimensionName]
    dimensions_limiting_prediction_eligibility: list[UncertaintyDimensionName]
    methodology: str


class UncertaintyAssessment(BaseModel):
    dimensions: list[UncertaintyDimensionAssessment]
    overall: OverallUncertaintySummary
