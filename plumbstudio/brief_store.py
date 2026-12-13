"""Persist briefs and brand guidelines in the local PlumbStudio workspace."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from ._io import write_json_atomic
from .importer import load_brand_guidelines, load_brief
from .models import BrandGuidelines, BrandProfile, Brief


PathLike = Union[str, Path]

# The id given to the brand migrated from a pre-brands workspace's brand.json.
LEGACY_BRAND_ID = "my-brand"


class BriefStore:
    """Load and save briefs and brand guidelines under ``workspace/.plumbstudio``."""

    def __init__(self, workspace_dir: PathLike):
        self.workspace_dir = Path(workspace_dir)
        self.root = self.workspace_dir / ".plumbstudio"
        self.briefs_path = self.root / "briefs.json"
        self.brand_path = self.root / "brand.json"
        self.brands_path = self.root / "brands.json"

    def load(self) -> Dict[str, Any]:
        """Return the saved briefs and brand guidelines."""
        return {"briefs": self.load_briefs(), "brand": self.load_brand()}

    def save(
        self,
        brief: Optional[Brief] = None,
        brand: Optional[BrandGuidelines] = None,
        briefs: Optional[List[Brief]] = None,
    ) -> None:
        """Save a brief, a list of briefs, and/or brand guidelines."""
        if briefs is not None:
            self.save_briefs(briefs)
        if brief is not None:
            self.save_brief(brief)
        if brand is not None:
            self.save_brand(brand)

    def load_briefs(self) -> List[Brief]:
        """Load every brief from ``.plumbstudio/briefs.json``."""
        data = self._read_json(self.briefs_path)
        if data is None:
            return []
        return [_copy_brief(item) for item in _brief_items(data)]

    def save_briefs(self, briefs: List[Brief]) -> None:
        """Replace ``briefs.json`` with the given briefs."""
        payload = {"briefs": [brief.to_dict() for brief in briefs]}
        write_json_atomic(self.briefs_path, payload)

    def load_brief(self, brief_id: Optional[str] = None) -> Optional[Brief]:
        """Return one brief. With no id, return the first saved brief."""
        briefs = self.load_briefs()
        if not briefs:
            return None
        if brief_id is None:
            return briefs[0]
        for brief in briefs:
            if brief.brief_id == brief_id:
                return brief
        return None

    def save_brief(self, brief: Brief) -> None:
        """Insert or replace a brief by ``brief_id``."""
        briefs = self.load_briefs()
        replaced = False
        for index, existing in enumerate(briefs):
            if existing.brief_id == brief.brief_id:
                briefs[index] = brief
                replaced = True
                break
        if not replaced:
            briefs.append(brief)
        self.save_briefs(briefs)

    def load_brand(self) -> Optional[BrandGuidelines]:
        """Load brand guidelines from ``.plumbstudio/brand.json``."""
        data = self._read_json(self.brand_path)
        if not isinstance(data, dict) or not data:
            return None
        return BrandGuidelines.from_dict(dict(data))

    def save_brand(self, brand: BrandGuidelines) -> None:
        """Write brand guidelines to ``.plumbstudio/brand.json``."""
        write_json_atomic(self.brand_path, brand.to_dict())

    def remove_briefs(self, brief_ids) -> None:
        """Drop the briefs with these ids (no write when none match)."""
        ids = set(brief_ids)
        briefs = self.load_briefs()
        kept = [brief for brief in briefs if brief.brief_id not in ids]
        if len(kept) != len(briefs):
            self.save_briefs(kept)

    # -- brand profiles ----------------------------------------------------

    def load_brands(self) -> Tuple[List[BrandProfile], str]:
        """The brand profiles and the active brand's id ("" when there are none).

        A workspace from before brand profiles has only ``brand.json``: it is offered as one
        brand, "My brand", so its voice and rules carry over. Nothing is written until a save.
        """
        data = self._read_json(self.brands_path)
        if isinstance(data, dict) and isinstance(data.get("brands"), list):
            brands = [BrandProfile.from_dict(dict(item)) for item in data["brands"] if isinstance(item, dict)]
            ids = [brand.brand_id for brand in brands]
            active = data.get("active")
            return brands, active if active in ids else (ids[0] if ids else "")
        legacy = self.load_brand()
        if legacy is None:
            return [], ""
        brand = BrandProfile(brand_id=LEGACY_BRAND_ID, name="My brand", **legacy.to_dict())
        return [brand], brand.brand_id

    def save_brands(self, brands: List[BrandProfile], active: str = "") -> None:
        write_json_atomic(self.brands_path, {"active": active, "brands": [b.to_dict() for b in brands]})

    def upsert_brand(self, brand: BrandProfile, make_active: bool = True) -> None:
        """Insert or replace a brand by id; by default it becomes the active brand."""
        brands, active = self.load_brands()
        brands = [b for b in brands if b.brand_id != brand.brand_id] + [brand]
        self.save_brands(brands, brand.brand_id if make_active or not active else active)

    def set_active_brand(self, brand_id: str) -> None:
        brands, _active = self.load_brands()
        if any(b.brand_id == brand_id for b in brands):
            self.save_brands(brands, brand_id)

    def remove_brand(self, brand_id: str) -> None:
        """Delete a brand; the first remaining one becomes active if it was."""
        brands, active = self.load_brands()
        brands = [b for b in brands if b.brand_id != brand_id]
        if active == brand_id:
            active = brands[0].brand_id if brands else ""
        self.save_brands(brands, active)

    def import_brief(self, path: PathLike) -> Brief:
        """Validate a brief JSON file and store it."""
        brief = load_brief(path)
        self.save_brief(brief)
        return brief

    def export_brief(self, brief: Brief, path: PathLike) -> Path:
        """Write one brief to a JSON file outside the store."""
        target = Path(path)
        write_json_atomic(target, brief.to_dict())
        return target

    def import_brand(self, path: PathLike) -> BrandGuidelines:
        """Load brand guidelines from a JSON file and store them."""
        brand = load_brand_guidelines(path)
        self.save_brand(brand)
        return brand

    def export_brand(self, brand: BrandGuidelines, path: PathLike) -> Path:
        """Write brand guidelines to a JSON file outside the store."""
        target = Path(path)
        write_json_atomic(target, brand.to_dict())
        return target

    def _read_json(self, path: Path) -> Any:
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"Could not read {path.name}: {exc}") from exc


def _brief_items(data: Any) -> List[Dict[str, Any]]:
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if isinstance(data, dict):
        briefs = data.get("briefs")
        if isinstance(briefs, list):
            return [item for item in briefs if isinstance(item, dict)]
        if any(key in data for key in ("product", "brief_id", "benefit")):
            return [data]
    raise ValueError("briefs.json must contain a brief object or a briefs list")


def _copy_brief(item: Dict[str, Any]) -> Brief:
    return Brief.from_dict(dict(item))


# What BriefStore raises for unreadable or malformed files.
STORE_ERRORS = (OSError, ValueError, TypeError, KeyError, AttributeError)


def store_for_workspace(workspace_path: PathLike) -> BriefStore:
    """Return the brief store that belongs to a workspace file.

    BriefStore appends ``.plumbstudio`` itself, so a workspace already inside
    that folder is rooted one level up.
    """
    folder = Path(workspace_path).parent
    if folder.name == ".plumbstudio":
        folder = folder.parent
    return BriefStore(folder)


def find_saved_brief(workspace_path: PathLike, brief_id: str) -> Optional[Brief]:
    """Return the saved brief, or None when it is missing or unreadable."""
    try:
        return store_for_workspace(workspace_path).load_brief(brief_id)
    except STORE_ERRORS:
        return None
