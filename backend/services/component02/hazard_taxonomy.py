from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent
REPO_ROOT = BACKEND_ROOT.parent
TAXONOMY_FILE = REPO_ROOT / "config" / "hazard_taxonomy.json"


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
    def __init__(self, taxonomy_file: Path = TAXONOMY_FILE) -> None:
        self.taxonomy_file = taxonomy_file
        self.version, self._entries = self._load(taxonomy_file)
        self._by_id = {entry.hazard_id: entry for entry in self._entries}
        self._by_name = {entry.name.lower(): entry for entry in self._entries}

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


HAZARD_TAXONOMY = HazardTaxonomy()
