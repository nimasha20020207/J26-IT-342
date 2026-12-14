from datetime import date, datetime
import json
from pathlib import Path

from fastapi import APIRouter, HTTPException

from schemas.component02.forecast import (
    ForecastRequest,
    ForecastResponse,
    HeatZonesResponse,
    HazardTaxonomyEntryResponse,
    HazardTaxonomyResponse,
    EvidenceNormalizedSummaryResponse,
    EvidenceTemporalModelResponse,
    TrailLocationResponse,
    WeatherSummary,
)
from schemas.component02.hazard_rule_engine import HazardRuleEngineResponse
from schemas.component02.adaptive_fusion import AdaptiveFusionResponse
from schemas.component02.hybrid_assessment import HybridAssessmentResponse
from services.component02.hazard_taxonomy import HAZARD_TAXONOMY
from services.component02.trail_hazard_knowledge_base import build_knowledge_base
from services.component02.hazard_rule_engine import assess_trail_hazards
from services.component02.adaptive_fusion import assess_adaptive_fusion
from services.component02.hybrid_assessment import assess_hybrid_hazards
from services.component02.evidence_temporal import (
    EvidenceStatus,
    TemporalPrecision,
    VerificationStatus,
)
from services.component02.forecast_service import (
    generate_live_forecast,
    get_spatial_heat_zones,
    get_trail_catalog,
)
from services.component02.weather_service import WeatherProviderError, get_trail_weather

router = APIRouter(tags=["Hazard Forecasting & Heat Zones"])


@router.post("/forecasts", response_model=ForecastResponse)
def create_forecast(request: ForecastRequest) -> ForecastResponse:
    """
    Generate reliability-aware hazard forecast for a trail using live weather
    and the trained Baseline 03 Adaptive Fusion Model.
    """
    try:
        return generate_live_forecast(request)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except WeatherProviderError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.get("/weather", response_model=WeatherSummary)
def get_weather(trail_name: str, forecast_date: date) -> WeatherSummary:
    """
    Retrieve real-time meteorological observations and Open-Meteo forecasts for a trail.
    """
    try:
        return get_trail_weather(trail_name, forecast_date)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except WeatherProviderError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.get("/forecasts/heat-zones", response_model=HeatZonesResponse)
def get_heat_zones() -> HeatZonesResponse:
    """
    Retrieve spatial risk heat zones and GeoJSON features across all 15 Sri Lankan hiking trails
    for visualization in the Flutter mobile application map.
    """
    try:
        return get_spatial_heat_zones()
    except Exception as error:
        raise HTTPException(status_code=500, detail=f"Could not load spatial heat zones: {error}") from error


@router.get("/trails", response_model=list[TrailLocationResponse])
def get_trails() -> list[TrailLocationResponse]:
    """
    Retrieve the directory of all 15 monitored hiking trails with terrain metadata.
    """
    return get_trail_catalog()


@router.get("/hazards/taxonomy", response_model=HazardTaxonomyResponse)
def get_hazard_taxonomy() -> HazardTaxonomyResponse:
    """
    Retrieve the centralized configurable hazard taxonomy and assessment metadata.
    """
    hazards = [
        HazardTaxonomyEntryResponse(
            hazard_id=entry.hazard_id,
            name=entry.name,
            description=entry.description,
            hazard_group=entry.hazard_group,
            relevant_input_sources=list(entry.relevant_input_sources),
            environmental_features=list(entry.environmental_features),
            terrain_features=list(entry.terrain_features),
            ecological_features=list(entry.ecological_features),
            weather_dependency=entry.weather_dependency,
            assessment_methodology=entry.assessment_methodology,
        )
        for entry in HAZARD_TAXONOMY.all()
    ]
    return HazardTaxonomyResponse(
        version=HAZARD_TAXONOMY.version,
        hazards=hazards,
        sources=HAZARD_TAXONOMY.source_registry["sources"],
        source_aliases=HAZARD_TAXONOMY.source_registry["aliases"],
        feature_audit=HAZARD_TAXONOMY.feature_audit(),
        ecological_evidence=HAZARD_TAXONOMY.ecological_evidence,
    )


@router.get("/hazards/knowledge-base")
def get_hazard_knowledge_base() -> dict:
    """Return the read-only, evidence-qualified Component 2 hazard knowledge base."""
    return build_knowledge_base()


@router.get(
    "/hazards/rule-assessments",
    response_model=HazardRuleEngineResponse,
)
def get_hazard_rule_assessments(
    trail_name: str,
    forecast_date: date,
) -> HazardRuleEngineResponse:
    """Evaluate configured relationship rules without changing forecast behavior."""
    try:
        return assess_trail_hazards(trail_name, forecast_date)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except WeatherProviderError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.get(
    "/hazards/adaptive-fusion",
    response_model=AdaptiveFusionResponse,
)
def get_adaptive_hazard_fusion(
    trail_name: str,
    forecast_date: date,
) -> AdaptiveFusionResponse:
    """Select category-specific evidence without changing forecast behavior."""
    try:
        return assess_adaptive_fusion(trail_name, forecast_date)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except WeatherProviderError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.get(
    "/hazards/hybrid-assessments",
    response_model=HybridAssessmentResponse,
)
def get_hybrid_hazard_assessments(
    trail_name: str,
    forecast_date: date,
    hazard_id: str | None = None,
    assessment_timestamp: datetime | None = None,
) -> HybridAssessmentResponse:
    """Orchestrate Phase 1-6 evidence assessments without invoking forecasts."""
    try:
        return assess_hybrid_hazards(
            trail_name,
            forecast_date,
            hazard_id=hazard_id,
            assessment_timestamp=assessment_timestamp,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except WeatherProviderError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.get("/evidence/temporal-model", response_model=EvidenceTemporalModelResponse)
def get_evidence_temporal_model() -> EvidenceTemporalModelResponse:
    return EvidenceTemporalModelResponse(
        schema_version="phase2-1.0",
        temporal_precision_types=[item.value for item in TemporalPrecision],
        evidence_status_types=[item.value for item in EvidenceStatus],
        verification_status_types=[item.value for item in VerificationStatus],
        prohibited_substitution=True,
        fields={
            "record_id": "Stable normalized evidence record identifier",
            "source_type": "Canonical source type",
            "source_identifier": "Workbook, provider, or source dataset identifier",
            "source_file": "Preserved source workbook filename",
            "publication_date": "Date the source was published or reported",
            "publication_precision": "exact, date_only, month, year, or unknown",
            "incident_date": "Verified or approximate actual incident date",
            "incident_precision": "exact, approximate, date_only, month, year, or unknown",
            "incident_verification_status": "unverified, source_verified, or independently_verified",
            "hazard_ids": "Stable taxonomy IDs",
            "hazard_mentions": "NLP mention IDs only",
            "verified_incident": "Whether evidence is an independently reviewable incident",
            "evidence_status": "NLP mention, report, historical, or verified incident status",
            "date_substitution_used": "Must remain false",
        },
    )


@router.get("/evidence/normalized-summary", response_model=EvidenceNormalizedSummaryResponse)
def get_normalized_evidence_summary() -> EvidenceNormalizedSummaryResponse:
    repo_root = Path(__file__).resolve().parents[3]
    json_path = repo_root / "ML_models" / "component02" / "outputs" / "normalized_evidence_records.json"
    if not json_path.is_file():
        return EvidenceNormalizedSummaryResponse(
            schema_version="phase2-1.0",
            record_count=0,
            limitations=[
                "Normalized evidence output has not been generated.",
                "Run normalize_evidence_records.py without modifying the source workbooks.",
            ],
        )
    with json_path.open("r", encoding="utf-8") as file:
        data = json.load(file)
    return EvidenceNormalizedSummaryResponse(
        schema_version=str(data.get("schema_version", "phase2-1.0")),
        record_count=int(data.get("record_count", 0)),
        limitations=list(data.get("limitations", [])),
    )