from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum
from math import isnan
from typing import Any, Optional


class TemporalPrecision(str, Enum):
    EXACT = "exact"
    APPROXIMATE = "approximate"
    DATE_ONLY = "date_only"
    MONTH = "month"
    YEAR = "year"
    UNKNOWN = "unknown"


class EvidenceStatus(str, Enum):
    NLP_HAZARD_MENTION = "nlp_hazard_mention"
    CROWDSOURCED_REPORT = "crowdsourced_report"
    UNVERIFIED_REPORT = "unverified_report"
    UNVERIFIED_HISTORICAL = "unverified_historical"
    VERIFIED_INCIDENT = "verified_incident"
    APPROXIMATE_INCIDENT = "approximate_incident"
    NO_CONFIRMED_INCIDENT = "no_confirmed_incident"


class VerificationStatus(str, Enum):
    UNVERIFIED = "unverified"
    SOURCE_VERIFIED = "source_verified"
    INDEPENDENTLY_VERIFIED = "independently_verified"


@dataclass
class IncidentDate:
    date: Optional[date] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    precision: TemporalPrecision = TemporalPrecision.UNKNOWN
    verification_status: VerificationStatus = VerificationStatus.UNVERIFIED
    source_notes: Optional[str] = None

    def __post_init__(self) -> None:
        if self.precision == TemporalPrecision.EXACT and self.date is None:
            raise ValueError("exact incident dates require date")
        if self.precision in {
            TemporalPrecision.APPROXIMATE,
            TemporalPrecision.DATE_ONLY,
        } and self.date is None and self.start_date is None:
            raise ValueError(
                f"{self.precision.value} incident dates require date or start_date"
            )
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError("start_date must be on or before end_date")
        if self.date and (self.start_date or self.end_date):
            raise ValueError("date and ranged incident dates cannot be combined")

    def model_dump(self, mode: str = "python") -> dict:
        del mode
        return {
            "date": self.date.isoformat() if self.date else None,
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "end_date": self.end_date.isoformat() if self.end_date else None,
            "precision": self.precision.value,
            "verification_status": self.verification_status.value,
            "source_notes": self.source_notes,
        }


@dataclass
class PublicationDate:
    date: Optional[date] = None
    precision: TemporalPrecision = TemporalPrecision.UNKNOWN
    source_timestamp_present: bool = False

    def __post_init__(self) -> None:
        if self.precision == TemporalPrecision.EXACT and self.date is None:
            raise ValueError("exact publication dates require date")
        if self.precision == TemporalPrecision.UNKNOWN and self.date is not None:
            raise ValueError("publication date with a value requires a precision")

    def model_dump(self, mode: str = "python") -> dict:
        del mode
        return {
            "date": self.date.isoformat() if self.date else None,
            "precision": self.precision.value,
            "source_timestamp_present": self.source_timestamp_present,
        }


@dataclass
class EvidenceRecord:
    record_id: str
    source_type: str
    source_identifier: str
    source_file: str
    publication_date: PublicationDate
    incident_date: IncidentDate
    location_text: Optional[str] = None
    trail_name: Optional[str] = None
    trail_id: Optional[str] = None
    hazard_ids: list[str] = field(default_factory=list)
    hazard_mentions: list[str] = field(default_factory=list)
    verified_incident: bool = False
    evidence_status: EvidenceStatus = EvidenceStatus.NO_CONFIRMED_INCIDENT
    raw_content: Optional[str] = None
    date_substitution_used: bool = False

    def __post_init__(self) -> None:
        if self.date_substitution_used:
            raise ValueError(
                "publication dates must not be substituted for incident dates"
            )
        if (
            self.verified_incident
            and self.incident_date.precision == TemporalPrecision.UNKNOWN
        ):
            raise ValueError(
                "verified incidents require a defined incident temporal precision"
            )
        if self.verified_incident and not self.hazard_ids:
            raise ValueError("verified incidents require at least one hazard ID")
        if (
            self.evidence_status == EvidenceStatus.NLP_HAZARD_MENTION
            and self.verified_incident
        ):
            raise ValueError(
                "NLP hazard mentions cannot be marked as verified incidents"
            )

    def model_dump(self, mode: str = "python") -> dict:
        del mode
        return {
            "record_id": self.record_id,
            "source_type": self.source_type,
            "source_identifier": self.source_identifier,
            "source_file": self.source_file,
            "publication_date": self.publication_date.model_dump(),
            "incident_date": self.incident_date.model_dump(),
            "location_text": self.location_text,
            "trail_name": self.trail_name,
            "trail_id": self.trail_id,
            "hazard_ids": self.hazard_ids,
            "hazard_mentions": self.hazard_mentions,
            "verified_incident": self.verified_incident,
            "evidence_status": self.evidence_status.value,
            "raw_content": self.raw_content,
            "date_substitution_used": self.date_substitution_used,
        }


def parse_publication_date(value: Any) -> PublicationDate:
    if value is None:
        return PublicationDate()
    if isinstance(value, float) and isnan(value):
        return PublicationDate()

    if isinstance(value, datetime):
        if (
            value.hour == 0
            and value.minute == 0
            and value.second == 0
            and value.microsecond == 0
        ):
            return PublicationDate(
                date=value.date(),
                precision=TemporalPrecision.DATE_ONLY,
                source_timestamp_present=True,
            )
        return PublicationDate(
            date=value.date(),
            precision=TemporalPrecision.EXACT,
            source_timestamp_present=True,
        )
    if isinstance(value, date):
        return PublicationDate(
            date=value,
            precision=TemporalPrecision.DATE_ONLY,
            source_timestamp_present=True,
        )

    text = str(value).strip()
    if not text:
        return PublicationDate()

    normalized = text.replace(".", "-").replace("/", "-")
    for pattern in ("%Y-%m-%d", "%Y-%m", "%Y"):
        try:
            parsed = datetime.strptime(normalized, pattern)
            if pattern == "%Y-%m-%d":
                return PublicationDate(
                    date=parsed.date(),
                    precision=TemporalPrecision.DATE_ONLY,
                    source_timestamp_present=True,
                )
            if pattern == "%Y-%m":
                return PublicationDate(
                    date=parsed.date().replace(day=1),
                    precision=TemporalPrecision.MONTH,
                    source_timestamp_present=True,
                )
            return PublicationDate(
                date=parsed.date().replace(month=1, day=1),
                precision=TemporalPrecision.YEAR,
                source_timestamp_present=True,
            )
        except ValueError:
            continue
    return PublicationDate()
