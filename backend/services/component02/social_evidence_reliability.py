from __future__ import annotations

import json
import re
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from services.component02.evidence_temporal import TemporalPrecision
from services.component02.hazard_taxonomy import HAZARD_TAXONOMY
from services.component02.trail_locations import TRAIL_COORDINATES


BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent
REPO_ROOT = BACKEND_ROOT.parent
DEFAULT_CONFIG_PATH = REPO_ROOT / "config" / "social_reliability_config.json"

_DIRECT_OBSERVATION = re.compile(
    r"\b(i saw|we saw|i witnessed|we witnessed|i experienced|we experienced|"
    r"i encountered|we encountered|i observed|we observed|"
    r"was blocked|were trapped|was trapped|were rescued|was rescued|"
    r"we were|i was|during our hike|when we hiked)\b",
    re.IGNORECASE,
)
_INCIDENT_TERMS = re.compile(
    r"\b(rescue|rescued|stranded|trapped|accident|injured|injury|"
    r"landslide occurred|flooded|overflowed|evacuated|missing hikers)\b",
    re.IGNORECASE,
)
_HISTORICAL_TERMS = re.compile(
    r"\b(historically|in the past|years ago|previously|last year|"
    r"historical record|was reported in)\b",
    re.IGNORECASE,
)
_OPINION_TERMS = re.compile(
    r"\b(could|might|may|possibly|probably|i think|we think|"
    r"i believe|we believe|should be|likely to)\b",
    re.IGNORECASE,
)
_CONDITION_TERMS = re.compile(
    r"\b(muddy|slippery|overgrown|foggy|windy|steep|wet|"
    r"poor condition|damaged|eroded|blocked trail|leech|wildlife)\b",
    re.IGNORECASE,
)


def load_config(config_path: Path = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    if not config_path.is_file():
        raise FileNotFoundError(f"Social reliability configuration not found: {config_path}")
    with config_path.open("r", encoding="utf-8") as file:
        config = json.load(file)
    weights = config["component_weights"]
    expected_dimensions = {
        "source_credibility",
        "geographic_relevance",
        "temporal_relevance",
        "nlp_extraction_confidence",
        "evidence_specificity",
        "independent_corroboration",
    }
    if set(weights) != expected_dimensions:
        raise ValueError("Reliability configuration must define all six component weights.")
    if any(float(weight) < 0 for weight in weights.values()):
        raise ValueError("Reliability component weights cannot be negative.")
    if not 0.999999 <= sum(float(weight) for weight in weights.values()) <= 1.000001:
        raise ValueError("Reliability component weights must sum to 1.")
    return config


def _parse_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value]
    if value is None:
        return []
    if isinstance(value, float):
        return []
    text = str(value).strip()
    if not text:
        return []
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return [item.strip() for item in text.split(";") if item.strip()]
    if isinstance(parsed, list):
        return [str(item) for item in parsed]
    return []


def _as_date(value: Any):
    from datetime import date, datetime

    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def source_credibility(record: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    source_id = str(record.get("source_identifier") or "").casefold()
    scores = config["source_credibility"]["scores_by_source_identifier"]
    value = scores.get(source_id)
    if value is None:
        return {
            "score": None,
            "status": "missing",
            "explanation": f"No configured credibility prior for source identifier '{source_id or 'unknown'}'.",
        }
    return {
        "score": float(value),
        "status": "provisional_prior",
        "explanation": (
            f"Configured provisional source prior for '{source_id}'; "
            "not a verified probability of truth."
        ),
    }


def geographic_relevance(record: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    scores = config["geographic_relevance"]["scores"]
    relation = str(record.get("geographic_relation") or "").casefold()
    explicit_mapping = {
        "exact_trail": "exact_trail",
        "known_trail_section": "known_trail_section",
        "nearby_area": "nearby_area",
        "broad_region": "broad_region",
    }
    if relation in explicit_mapping:
        key = explicit_mapping[relation]
        return {
            "score": scores[key],
            "status": key,
            "explanation": "Geographic relationship was explicitly supplied in the evidence record.",
        }

    location = str(record.get("location_text") or record.get("trail_name") or "").strip()
    if not location:
        return {
            "score": None,
            "status": "unknown",
            "explanation": "No location text is available.",
        }

    known_trails = {name.casefold() for name in TRAIL_COORDINATES}
    if location.casefold() in known_trails:
        return {
            "score": scores["exact_trail"],
            "status": "exact_trail",
            "explanation": "Location text exactly matches a configured trail name.",
        }

    return {
        "score": None,
        "status": "unknown",
        "explanation": (
            "Location text does not exactly match a configured trail; "
            "no nearby or regional relation was inferred."
        ),
    }


def temporal_relevance(
    record: dict[str, Any],
    config: dict[str, Any],
    as_of,
) -> dict[str, Any]:
    precision = str(record.get("incident_precision") or "unknown").casefold()
    factors = config["temporal_relevance"]["precision_factors"]
    if precision not in factors:
        precision = "unknown"
    if precision == TemporalPrecision.UNKNOWN.value:
        return {
            "score": None,
            "status": "unknown_incident_date",
            "explanation": "Incident date is unknown; publication date is not used as a substitute.",
        }

    selected_date = _as_date(record.get("incident_date"))
    if selected_date is None:
        start = _as_date(record.get("incident_start_date"))
        end = _as_date(record.get("incident_end_date"))
        if start and end:
            selected_date = start + (end - start) // 2
        else:
            selected_date = start
    if selected_date is None:
        return {
            "score": None,
            "status": "invalid_incident_date",
            "explanation": "Incident precision is specified but a usable incident date is absent or invalid.",
        }

    age_days = (as_of - selected_date).days
    if age_days < 0:
        return {
            "score": None,
            "status": "future_incident_date",
            "explanation": "Incident date is in the future relative to assessment time.",
        }
    half_life = float(config["temporal_relevance"]["half_life_days"])
    if half_life <= 0:
        raise ValueError("Temporal decay half-life must be positive.")
    precision_factor = factors[precision]
    if precision_factor is None:
        return {
            "score": None,
            "status": "unknown_incident_date",
            "explanation": f"Temporal precision '{precision}' is not scoreable.",
        }
    score = float(precision_factor) * (2 ** (-age_days / half_life))
    return {
        "score": min(1.0, max(0.0, score)),
        "status": precision,
        "explanation": (
            f"Incident date precision={precision}; age={age_days} day(s); "
            f"half-life={half_life:g} days. Publication date was not used."
        ),
    }


def classify_specificity(
    record: dict[str, Any],
    *,
    duplicate: bool = False,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if duplicate:
        category = "duplicate_or_repeated_content"
    else:
        content = str(record.get("raw_content") or "")
        source_type = str(record.get("source_type") or "")
        status = str(record.get("evidence_status") or "")
        if status == "unverified_historical" or source_type == "historical_disaster_records":
            category = "historical_reference"
        elif source_type == "news_articles" and _INCIDENT_TERMS.search(content):
            category = "news_incident"
        elif _DIRECT_OBSERVATION.search(content):
            category = "direct_observation"
        elif _HISTORICAL_TERMS.search(content):
            category = "historical_reference"
        elif _OPINION_TERMS.search(content):
            category = "opinion_or_speculation"
        elif _CONDITION_TERMS.search(content):
            category = "general_trail_condition"
        else:
            category = "unknown"

    config = config or load_config()
    score = config["evidence_specificity"]["scores"].get(category)
    return {
        "category": category,
        "status": category,
        "score": float(score) if score is not None else None,
        "explanation": {
            "direct_observation": "Text contains a first-person or explicit observed event statement.",
            "news_incident": "News source text contains an incident/rescue term; this is not independently verified by this classifier.",
            "general_trail_condition": "Text describes general trail conditions without a clear direct incident account.",
            "historical_reference": "Record is historical or text describes a past event.",
            "opinion_or_speculation": "Text uses opinion or possibility language.",
            "unknown": "No supported specificity pattern was found.",
            "duplicate_or_repeated_content": "Content is exact or near-duplicate for the same hazard mention.",
        }[category],
    }


def _normalized_content(record: dict[str, Any]) -> str:
    content = str(record.get("raw_content") or "")
    return re.sub(r"\s+", " ", content).strip().casefold()


def _geographic_scope(record: dict[str, Any]) -> str:
    supplied_scope = str(record.get("geographic_scope") or "").strip()
    if supplied_scope:
        return re.sub(r"\s+", " ", supplied_scope).casefold()
    return re.sub(
        r"\s+",
        " ",
        str(record.get("trail_name") or record.get("location_text") or ""),
    ).strip().casefold()


def corroboration_assessments(
    records: list[dict[str, Any]],
    config: dict[str, Any],
) -> dict[tuple[str, str], dict[str, Any]]:
    entries: list[tuple[dict[str, Any], str]] = []
    for record in records:
        record_id = str(record.get("record_id") or "")
        for hazard_id in _parse_list(record.get("hazard_ids")):
            entries.append((record, hazard_id))

    output: dict[tuple[str, str], dict[str, Any]] = {}
    duplicate_keys: set[tuple[str, str]] = set()
    threshold = float(config["corroboration"]["similarity_threshold"])
    min_length = int(config["corroboration"]["minimum_text_length_for_similarity"])
    max_date_gap = int(config["corroboration"]["maximum_incident_date_difference_days"])

    for index, (left, hazard_id) in enumerate(entries):
        left_id = str(left.get("record_id") or "")
        key = (left_id, hazard_id)
        left_text = _normalized_content(left)
        for right, right_hazard in entries[index + 1 :]:
            if hazard_id != right_hazard:
                continue
            right_id = str(right.get("record_id") or "")
            if left_id == right_id:
                continue
            right_text = _normalized_content(right)
            if not left_text or not right_text:
                continue
            same_text = left_text == right_text
            similar_text = (
                len(left_text) >= min_length
                and len(right_text) >= min_length
                and SequenceMatcher(None, left_text, right_text).ratio() >= threshold
            )
            if same_text or similar_text:
                duplicate_keys.add(key)
                duplicate_keys.add((right_id, hazard_id))

    for record, hazard_id in entries:
        record_id = str(record.get("record_id") or "")
        key = (record_id, hazard_id)
        if key in duplicate_keys:
            output[key] = {
                "score": None,
                "status": "duplicate_or_repeated",
                "independent_count": 0,
                "explanation": "Exact or near-duplicate content found for this hazard; it is not counted as independent corroboration.",
            }
            continue

        candidates = [
            (other, other_hazard)
            for other, other_hazard in entries
            if other_hazard == hazard_id
            and str(other.get("record_id") or "") != record_id
        ]
        independently_verified = 0
        for other, _ in candidates:
            left_geo = geographic_relevance(record, config)
            right_geo = geographic_relevance(other, config)
            if (
                left_geo["status"] != right_geo["status"]
                or left_geo["status"] == "unknown"
                or not _geographic_scope(record)
                or _geographic_scope(record) != _geographic_scope(other)
            ):
                continue
            left_date = _as_date(record.get("incident_date"))
            right_date = _as_date(other.get("incident_date"))
            if left_date is None or right_date is None:
                continue
            if abs((left_date - right_date).days) > max_date_gap:
                continue
            left_source = str(record.get("source_identifier") or "")
            right_source = str(other.get("source_identifier") or "")
            left_ref = str(record.get("source_reference") or "")
            right_ref = str(other.get("source_reference") or "")
            left_author = str(record.get("author_identity") or "")
            right_author = str(other.get("author_identity") or "")
            if (
                left_source
                and right_source
                and left_source != right_source
                and left_ref
                and right_ref
                and left_ref != right_ref
                and left_author
                and right_author
                and left_author != right_author
            ):
                independently_verified += 1

        if independently_verified:
            score = independently_verified / (independently_verified + 1)
            output[key] = {
                "score": score,
                "status": "independent",
                "independent_count": independently_verified,
                "explanation": (
                    "Distinct source, reference, author, compatible hazard/location, "
                    "and compatible incident dates were established."
                ),
            }
        else:
            output[key] = {
                "score": None,
                "status": "uncertain",
                "independent_count": 0,
                "explanation": (
                    "Independence cannot be established from available author/reference "
                    "and incident-time metadata; no corroboration boost is assigned."
                ),
            }
    return output


def _nlp_scores_index(nlp_records: list[dict[str, Any]]) -> dict[tuple[str, str, str], float]:
    index: dict[tuple[str, str, str], float] = {}
    aliases = HAZARD_TAXONOMY.source_registry["aliases"]
    hazard_names = {
        entry.name.casefold(): entry.hazard_id for entry in HAZARD_TAXONOMY.all()
    }
    hazard_names.update(
        {
            "heavy rain": "HZ-WTH-001",
            "strong wind": "HZ-WTH-002",
            "dense fog": "HZ-WTH-003",
            "landslides": "HZ-TEN-002",
            "landslide": "HZ-TEN-002",
            "rockfalls": "HZ-TEN-003",
            "rockfall": "HZ-TEN-003",
            "leopard sightings": "HZ-ECO-003",
            "monkey sightings": "HZ-ECO-007",
            "high leech activity": "HZ-ECO-001",
            "bugs or wasps activity": "HZ-ECO-009",
            "slippery or muddy trails": "HZ-TEN-001",
            "trail obstructions": "HZ-OPS-001",
        }
    )
    for row in nlp_records:
        source = str(row.get("source") or "").casefold()
        source = aliases.get(source, source)
        source_record_id = str(row.get("record_id") or "").strip()
        raw_scores = row.get("hazard_scores")
        try:
            scores = json.loads(raw_scores) if isinstance(raw_scores, str) else raw_scores
        except (json.JSONDecodeError, TypeError):
            continue
        if not isinstance(scores, dict):
            continue
        for label, score in scores.items():
            hazard_id = hazard_names.get(str(label).casefold())
            try:
                numeric_score = float(score)
            except (TypeError, ValueError):
                continue
            if hazard_id and 0 <= numeric_score <= 1:
                index[(source, source_record_id, hazard_id)] = numeric_score
    return index


def assess_records(
    records: list[dict[str, Any]],
    nlp_records: list[dict[str, Any]],
    *,
    as_of,
    config: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    from datetime import date

    if not isinstance(as_of, date):
        raise TypeError("as_of must be a datetime.date")
    config = config or load_config()
    corroboration = corroboration_assessments(records, config)
    nlp_index = _nlp_scores_index(nlp_records)
    output: list[dict[str, Any]] = []

    for record in records:
        hazard_ids = _parse_list(record.get("hazard_ids"))
        if not hazard_ids:
            output.append(
                _unassessed_record(
                    record,
                    None,
                    "no_hazard_mention",
                    "No hazard category is associated with this evidence record.",
                    config_version=config["version"],
                    as_of=as_of.isoformat(),
                )
            )
            continue

        for hazard_id in dict.fromkeys(hazard_ids):
            entry = HAZARD_TAXONOMY.get_by_id(hazard_id)
            if entry is None:
                output.append(
                    _unassessed_record(
                        record,
                        hazard_id,
                        "unsupported_hazard_id",
                        "Hazard ID is not in the active taxonomy.",
                        config_version=config["version"],
                        as_of=as_of.isoformat(),
                    )
                )
                continue

            if entry.hazard_group == "ecological_biological":
                ecological = HAZARD_TAXONOMY.ecological_assessment_status(
                    hazard_id,
                    trail_name=record.get("trail_name"),
                    evidence_context={
                        "trail_evidence_verified": bool(record.get("trail_evidence_verified", False)),
                        "confirmed_species_sighting": bool(record.get("confirmed_species_sighting", False)),
                        "event_type": record.get("event_type", "sighting"),
                    },
                )
                output.append(
                    _unassessed_record(
                        record,
                        hazard_id,
                        ecological["status"].lower(),
                        ecological["reason"],
                        config_version=config["version"],
                        as_of=as_of.isoformat(),
                    )
                )
                continue

            source = source_credibility(record, config)
            geo = geographic_relevance(record, config)
            temporal = temporal_relevance(record, config, as_of)
            corr = corroboration.get(
                (str(record.get("record_id") or ""), hazard_id),
                {
                    "score": None,
                    "status": "uncertain",
                    "independent_count": 0,
                    "explanation": "No supportable independent corroboration evidence was found.",
                },
            )
            specificity = classify_specificity(
                record,
                duplicate=corr["status"] == "duplicate_or_repeated",
                config=config,
            )
            nlp_score = nlp_index.get(
                (
                    HAZARD_TAXONOMY.source_registry["aliases"].get(
                        str(record.get("source_identifier") or "").casefold(),
                        str(record.get("source_identifier") or "").casefold(),
                    ),
                    str(record.get("record_id") or "").rsplit(":", 1)[-1],
                    hazard_id,
                )
            )
            nlp = {
                "score": nlp_score,
                "status": "uncalibrated_model_score" if nlp_score is not None else "missing",
                "explanation": (
                    "Raw zero-shot extraction score; not calibrated and not a hazard occurrence probability."
                    if nlp_score is not None
                    else "No matching hazard-specific NLP confidence was available."
                ),
            }
            dimensions = {
                "source_credibility": source,
                "geographic_relevance": geo,
                "temporal_relevance": temporal,
                "nlp_extraction_confidence": nlp,
                "evidence_specificity": specificity,
                "independent_corroboration": corr,
            }
            available = {
                name: float(detail["score"])
                for name, detail in dimensions.items()
                if detail.get("score") is not None
            }
            required = set(config["required_scored_dimensions"])
            weights = config["component_weights"]
            missing_required = sorted(required - set(available))
            duplicate = corr["status"] == "duplicate_or_repeated"
            if duplicate:
                status = "duplicate_or_repeated"
                total_score = None
                explanation = "Duplicate evidence is retained for audit but receives no composite reliability score."
            elif len(available) < int(config["minimum_scored_dimensions"]) or missing_required:
                status = "insufficient_evidence"
                total_score = None
                explanation = (
                    f"Only {len(available)} of 6 dimensions are scoreable; "
                    f"required dimensions missing: {missing_required}."
                )
            else:
                weight_total = sum(float(weights[name]) for name in available)
                total_score = sum(
                    float(weights[name]) * score for name, score in available.items()
                ) / weight_total
                total_score = min(1.0, max(0.0, total_score))
                status = "scored"
                explanation = (
                    f"Weighted mean over {len(available)} available dimensions; "
                    "missing dimensions were excluded and weights renormalized."
                )

            output.append(
                {
                    "record_id": record.get("record_id"),
                    "hazard_id": hazard_id,
                    "source_type": record.get("source_type"),
                    "source_identifier": record.get("source_identifier"),
                    "trail_name": record.get("trail_name"),
                    "evidence_status": record.get("evidence_status"),
                    "reliability_status": status,
                    "evidence_reliability_score": total_score,
                    "dimension_scores": {
                        name: detail.get("score") for name, detail in dimensions.items()
                    },
                    "dimension_statuses": {
                        name: detail.get("status") for name, detail in dimensions.items()
                    },
                    "dimension_explanations": {
                        name: detail.get("explanation") for name, detail in dimensions.items()
                    },
                    "available_dimension_count": len(available),
                    "missing_required_dimensions": missing_required,
                    "corroboration_status": corr["status"],
                    "independent_corroboration_count": corr["independent_count"],
                    "reliability_explanation": explanation,
                    "configuration_version": config["version"],
                    "assessment_as_of": as_of.isoformat(),
                    "is_hazard_risk_or_probability": False,
                }
            )
    return output


def _unassessed_record(
    record: dict[str, Any],
    hazard_id: str | None,
    status: str,
    reason: str,
    *,
    config_version: str,
    as_of: str,
) -> dict[str, Any]:
    dimensions = [
        "source_credibility",
        "geographic_relevance",
        "temporal_relevance",
        "nlp_extraction_confidence",
        "evidence_specificity",
        "independent_corroboration",
    ]
    return {
        "record_id": record.get("record_id"),
        "hazard_id": hazard_id,
        "source_type": record.get("source_type"),
        "source_identifier": record.get("source_identifier"),
        "trail_name": record.get("trail_name"),
        "evidence_status": record.get("evidence_status"),
        "reliability_status": status,
        "evidence_reliability_score": None,
        "dimension_scores": {name: None for name in dimensions},
        "dimension_statuses": {name: status for name in dimensions},
        "dimension_explanations": {name: reason for name in dimensions},
        "available_dimension_count": 0,
        "missing_required_dimensions": dimensions,
        "corroboration_status": status,
        "independent_corroboration_count": 0,
        "reliability_explanation": reason,
        "configuration_version": config_version,
        "assessment_as_of": as_of,
        "is_hazard_risk_or_probability": False,
    }
