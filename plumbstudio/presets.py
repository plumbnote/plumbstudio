"""Reusable Brand Voice & Channel Preset Manager with JSON import/export."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from ._io import write_json_atomic
from .models import BrandGuidelines


@dataclass
class BrandPreset:
    """A reusable brand voice, editorial guideline, and channel selection preset."""

    name: str
    description: str = ""
    brand: BrandGuidelines = field(default_factory=BrandGuidelines)
    channels: List[str] = field(default_factory=lambda: ["Email", "Social"])
    preset_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])

    def to_dict(self) -> Dict[str, Any]:
        return {
            "preset_id": self.preset_id,
            "name": self.name,
            "description": self.description,
            "brand": self.brand.to_dict(),
            "channels": list(self.channels),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BrandPreset":
        brand_raw = data.get("brand") or {}
        brand = (
            brand_raw
            if isinstance(brand_raw, BrandGuidelines)
            else BrandGuidelines.from_dict(dict(brand_raw))
        )
        channels = list(data.get("channels") or ["Email", "Social"])
        return cls(
            preset_id=str(data.get("preset_id") or str(uuid.uuid4())[:8]),
            name=str(data.get("name") or "Untitled Preset"),
            description=str(data.get("description") or ""),
            brand=brand,
            channels=channels,
        )


def builtin_presets() -> List[BrandPreset]:
    """Return default reusable brand voice & channel presets."""
    return [
        BrandPreset(
            preset_id="preset-field",
            name="Practical Field Voice",
            description="Concise, action-first tone for Email and Social.",
            brand=BrandGuidelines(
                voice="Practical and direct",
                editorial_guidelines="Lead with concrete workflow benefits.",
                banned_terms=["guaranteed", "revolutionary"],
                channel_max_lengths={"Email": 2000, "Social": 280, "LinkedIn": 1200, "Blog": 4000},
            ),
            channels=["Email", "Social"],
        ),
        BrandPreset(
            preset_id="preset-b2b",
            name="Executive B2B",
            description="Analytical, crisp tone for Email, LinkedIn, and Blog.",
            brand=BrandGuidelines(
                voice="Confident, crisp, and analytical",
                editorial_guidelines="Use active verbs and specific proof points.",
                banned_terms=["synergy", "disruptive", "magic"],
                channel_max_lengths={"Email": 2000, "Social": 280, "LinkedIn": 1300, "Blog": 4500},
            ),
            channels=["Email", "LinkedIn", "Blog"],
        ),
        BrandPreset(
            preset_id="preset-consumer",
            name="Warm Consumer",
            description="Inviting storytelling for Email and Social drops.",
            brand=BrandGuidelines(
                voice="Warm, vivid, and inviting",
                editorial_guidelines="Highlight sensory details and durability.",
                banned_terms=["cheap", "unbelievable"],
                channel_max_lengths={"Email": 1800, "Social": 260, "LinkedIn": 1000, "Blog": 3500},
            ),
            channels=["Email", "Social"],
        ),
    ]


class PresetManager:
    """Local JSON-backed manager for reusable brand voice & channel presets."""

    def __init__(self, workspace_dir: Optional[str | Path] = None) -> None:
        self.workspace_dir = Path(workspace_dir or ".plumbstudio")
        self.workspace_dir.mkdir(parents=True, exist_ok=True)
        self.presets_path = self.workspace_dir / "presets.json"
        self.presets: Dict[str, BrandPreset] = {}
        self.load_warning = ""  # set when presets.json was damaged; the UI shows it
        self.load()

    def load(self) -> None:
        self.load_warning = ""
        if not self.presets_path.exists():
            self.presets = {p.preset_id: p for p in builtin_presets()}
            return
        try:
            data = json.loads(self.presets_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            # Damaged presets must not stop the app from opening: use the built-ins,
            # but keep the damaged file, because the next save overwrites presets.json.
            self.presets = {p.preset_id: p for p in builtin_presets()}
            damaged = self.presets_path.with_name(self.presets_path.name + ".damaged")
            try:
                damaged.write_bytes(self.presets_path.read_bytes())
                kept = f" A copy was kept as {damaged.name}."
            except OSError:
                kept = ""
            self.load_warning = f"{self.presets_path.name} is damaged; using the built-in presets.{kept}"
            return
        raw_list = data.get("presets", []) if isinstance(data, dict) else data
        if not isinstance(raw_list, list):
            raw_list = []
        self.presets = {}
        for entry in raw_list:
            if isinstance(entry, dict):
                preset = BrandPreset.from_dict(entry)
                self.presets[preset.preset_id] = preset

    def save(self) -> None:
        write_json_atomic(self.presets_path, {"presets": [p.to_dict() for p in self.presets.values()]})

    def list_presets(self) -> List[BrandPreset]:
        return list(self.presets.values())

    def get_preset(self, preset_id: str) -> Optional[BrandPreset]:
        return self.presets.get(preset_id)

    def save_preset(self, preset: BrandPreset) -> BrandPreset:
        self.presets[preset.preset_id] = preset
        self.save()
        return preset

    def delete_preset(self, preset_id: str) -> bool:
        if preset_id in self.presets:
            del self.presets[preset_id]
            self.save()
            return True
        return False

    def export_json(self, path: str | Path) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {"presets": [p.to_dict() for p in self.presets.values()]}
        target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return target

    def import_json(self, path: str | Path) -> int:
        source = Path(path)
        data = json.loads(source.read_text(encoding="utf-8"))
        if isinstance(data, dict) and "presets" in data:
            entries = data["presets"]
        elif isinstance(data, list):
            entries = data
        elif isinstance(data, dict) and "name" in data:
            entries = [data]
        else:
            raise ValueError("Preset JSON must contain a 'presets' list or a single preset object.")

        imported = 0
        for entry in entries:
            if not isinstance(entry, dict) or not entry.get("name"):
                continue
            preset = BrandPreset.from_dict(entry)
            self.presets[preset.preset_id] = preset
            imported += 1
        if imported:
            self.save()
        return imported
