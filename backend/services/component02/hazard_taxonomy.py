from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent
REPO_ROOT = BACKEND_ROOT.parent
TAXONOMY_FILE = REPO_ROOT / "config" / "hazard_taxonomy.json"
SOURCE_REGISTRY_FILE = REPO_ROOT / "config" / "source_registry.json"
FEATURE_REGISTRY_FILE = REPO_ROOT / "config" / "feature_registry.json"
ECOLOGICAL_EVIDENCE_FILE = REPO_ROOT / "config" / "ecological_evidence_registry.json"


@dataclass(frozen=True)
class HazardTaxonomyEntry:
    hazard_id: str
    name: str
    description: str
    hazard_group: str
    relevant_input_sources: tuple[str, ...]
    environmental_features: tuple[str, ...]
    terrain_features: tuple[str, ...]
    ecological_features: tuple[str, ...]
    weather_dependency: str
    assessment_methodology: str


class HazardTaxonomy:
    def __init__(
        self,
        taxonomy_file: Path = TAXONOMY_FILE,
        source_registry_file: Path = SOURCE_REGISTRY_FILE,
        feature_registry_file: Path = FEATURE_REGISTRY_FILE,
        ecological_evidence_file: Path = ECOLOGICAL_EVIDENCE_FILE,
    ) -> None:
        self.taxonomy_file = taxonomy_file
        self.version, self._entries = self._load(taxonomy_file)
        self._by_id = {entry.hazard_id: entry for entry in self._entries}
        self._by_name = {entry.name.lower(): entry for entry in self._entries}
        self.source_registry = self._load_source_registry(source_registry_file)
        self.feature_registry = self._load_feature_registry(feature_registry_file)
        self.ecological_evidence = self._load_ecological_evidence(ecological_evidence_file)
        self._validate_integrity()

    @staticmethod
    def _load_source_registry(source_registry_file: Path) -> dict:
        if not source_registry_file.is_file():
            raise FileNotFoundError(f"Source registry not found: {source_registry_file}")
        with source_registry_file.open("r", encoding="utf-8") as file:
            return json.load(file)

    @staticmethod
    def _load_feature_registry(feature_registry_file: Path) -> dict:
        if not feature_registry_file.is_file():
            raise FileNotFoundError(f"Feature registry not found: {feature_registry_file}")
        with feature_registry_file.open("r", encoding="utf-8") as file:
            return json.load(file)

    @staticmethod
    def _load_ecological_evidence(ecological_evidence_file: Path) -> dict:
        if not ecological_evidence_file.is_file():
            raise FileNotFoundError(f"Ecological evidence registry not found: {ecological_evidence_file}")
        with ecological_evidence_file.open("r", encoding="utf-8") as file:
            return json.load(file)

    @staticmethod
    def _load(taxonomy_file: Path) -> tuple[str, tuple[HazardTaxonomyEntry, ...]]:
        if not taxonomy_file.is_file():
            raise FileNotFoundError(f"Hazard taxonomy not found: {taxonomy_file}")

        with taxonomy_file.open("r", encoding="utf-8") as file:
            document = json.load(file)

        entries: list[HazardTaxonomyEntry] = []
        seen_ids: set[str] = set()

        for item in document.get("hazards", []):
            hazard_id = item["hazard_id"]
            name = item["name"]
            if hazard_id in seen_ids:
                raise ValueError(f"Duplicate hazard ID in taxonomy: {hazard_id}")
            if name.lower() in {entry.name.lower() for entry in entries}:
                raise ValueError(f"Duplicate hazard name in taxonomy: {name}")
            seen_ids.add(hazard_id)

            entries.append(
                HazardTaxonomyEntry(
                    hazard_id=hazard_id,
                    name=name,
                    description=item["description"],
                    hazard_group=item["hazard_group"],
                    relevant_input_sources=tuple(item["relevant_input_sources"]),
                    environmental_features=tuple(item["environmental_features"]),
                    terrain_features=tuple(item["terrain_features"]),
                    ecological_features=tuple(item["ecological_features"]),
                    weather_dependency=item["weather_dependency"],
                    assessment_methodology=item["assessment_methodology"],
                )
            )

        if not entries:
            raise ValueError("Hazard taxonomy contains no hazards")

        allowed_dependencies = {"required", "conditional", "indirect", "none"}
        for entry in entries:
            if entry.weather_dependency not in allowed_dependencies:
                raise ValueError(
                    f"Invalid weather dependency for {entry.name}: {entry.weather_dependency}"
                )

        return str(document.get("version", "unversioned")), tuple(entries)

    def all(self) -> tuple[HazardTaxonomyEntry, ...]:
        return self._entries

    def get_by_id(self, hazard_id: str) -> HazardTaxonomyEntry | None:
        return self._by_id.get(hazard_id)

    def get_by_name(self, name: str) -> HazardTaxonomyEntry | None:
        return self._by_name.get(name.lower())

    def names(self) -> tuple[str, ...]:
        return tuple(entry.name for entry in self._entries)

    def group(self, group: str) -> tuple[HazardTaxonomyEntry, ...]:
        return tuple(entry for entry in self._entries if entry.hazard_group == group)

    def _validate_integrity(self) -> None:
        valid_sources = set(self.source_registry["sources"])

        feature_ids = set(self.feature_registry["features"])
        missing_features: list[str] = []
        invalid_sources: list[str] = []

        for entry in self._entries:
            for source in entry.relevant_input_sources:
                if source not in valid_sources:
                    invalid_sources.append(f"{entry.hazard_id}:{source}")

            for feature in (
                *entry.environmental_features,
                *entry.terrain_features,
                *entry.ecological_features,
            ):
                if feature not in feature_ids:
                    missing_features.append(f"{entry.hazard_id}:{feature}")

            if entry.hazard_group == "ecological_biological":
                if entry.hazard_id not in self.ecological_evidence["hazards"]:
                    raise ValueError(
                        f"Missing ecological evidence registry entry for {entry.hazard_id}"
                    )
                if entry.weather_dependency == "indirect":
                    raise ValueError(
                        f"Indirect weather dependency is not permitted until documented evidence "
                        f"is registered for {entry.name}"
                    )

        if invalid_sources:
            raise ValueError(
                "Taxonomy contains source identifiers outside source_registry.json: "
                + ", ".join(sorted(set(invalid_sources)))
            )
        if missing_features:
            raise ValueError(
                "Taxonomy contains features outside feature_registry.json: "
                + ", ".join(sorted(set(missing_features)))
            )

    def feature_status(self, feature: str) -> str:
        record = self.feature_registry["features"].get(feature)
        if record is None:
            return "UNAVAILABLE"
        return record["status"]

    def feature_audit(self) -> dict[str, list[dict]]:
        audit = {"AVAILABLE": [], "PLANNED": [], "UNAVAILABLE": []}
        for feature, record in sorted(self.feature_registry["features"].items()):
            audit[record["status"]].append({"feature": feature, **record})
        return audit

    def missing_features(
        self,
        hazard_id: str,
        provided_features: set[str],
    ) -> dict[str, list[str]]:
        entry = self.get_by_id(hazard_id)
        if entry is None:
            return {"missing": [], "unavailable": [], "unknown": []}

        required = set(
            (
                *entry.environmental_features,
                *entry.terrain_features,
                *entry.ecological_features,
            )
        )
        missing = sorted(required - provided_features)
        unavailable = sorted(
            feature
            for feature in missing
            if self.feature_status(feature) in {"UNAVAILABLE", "PLANNED"}
        )
        unknown = sorted(feature for feature in missing if feature not in self.feature_registry["features"])
        return {
            "missing": missing,
            "unavailable": unavailable,
            "unknown": unknown,
        }

    def ecological_assessment_status(
        self,
        hazard_id: str,
        *,
        trail_name: str | None = None,
        evidence_context: dict | None = None,
    ) -> dict:
        entry = self.get_by_id(hazard_id)
        if entry is None:
            return {
                "status": "NOT_SUPPORTED",
                "reason": "Unknown hazard ID.",
                "trail_name": trail_name,
            }
        if entry.hazard_group != "ecological_biological":
            return {
                "status": "NOT_SUPPORTED",
                "reason": "This method only evaluates ecological/biological hazard categories.",
                "trail_name": trail_name,
            }

        record = self.ecological_evidence["hazards"].get(hazard_id)
        if record is None:
            return {
                "status": "INSUFFICIENT_EVIDENCE",
                "reason": "No ecological evidence registry entry is available.",
                "trail_name": trail_name,
            }
        if not record["sri_lankan_presence_supported"]:
            return {
                "status": "NOT_SUPPORTED",
                "reason": record["reason"],
                "trail_name": trail_name,
            }

        context = evidence_context or {}
        event_type = str(context.get("event_type", "")).lower()
        if event_type in {"attack", "aggressive_encounter", "aggression"}:
            return {
                "status": "INSUFFICIENT_EVIDENCE",
                "reason": "Attack/aggression evidence is not an inferred sighting risk; use a separately validated incident category.",
                "trail_name": trail_name,
            }

        trail_supported = bool(context.get("trail_evidence_verified", False))
        species_sighting_verified = bool(context.get("confirmed_species_sighting", False))
        if not trail_supported or not species_sighting_verified:
            return {
                "status": "INSUFFICIENT_EVIDENCE",
                "reason": record["reason"],
                "trail_name": trail_name,
            }

        if event_type in {"sighting", "presence"}:
            return {
                "status": "SIGHTING_EVIDENCE",
                "reason": "Verified sighting/presence evidence exists. This status is not an attack or aggression probability.",
                "trail_name": trail_name,
            }

        return {
            "status": "INSUFFICIENT_EVIDENCE",
            "reason": "event_type must be 'sighting' or 'presence'; attack/aggression requires separate validated incident evidence.",
            "trail_name": trail_name,
        }


HAZARD_TAXONOMY = HazardTaxonomy()
