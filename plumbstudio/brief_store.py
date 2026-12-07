"""Persist briefs and brand guidelines in the local PlumbStudio workspace."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from .importer import load_brand_guidelines, load_brief
from .models import BrandGuidelines, Brief


PathLike = Union[str, Path]


class BriefStore:
    """Load and save briefs and brand guidelines under ``workspace/.plumbstudio``."""

    def __init__(self, workspace_dir: PathLike):
        self.workspace_dir = Path(workspace_dir)
        self.root = self.workspace_dir / ".plumbstudio"
        self.briefs_path = self.root / "briefs.json"
        self.brand_path = self.root / "brand.json"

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
        self._write_json(self.briefs_path, payload)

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
        self._write_json(self.brand_path, brand.to_dict())

    def import_brief(self, path: PathLike) -> Brief:
        """Validate a brief JSON file and store it."""
        brief = load_brief(path)
        self.save_brief(brief)
        return brief

    def export_brief(self, brief: Brief, path: PathLike) -> Path:
        """Write one brief to a JSON file outside the store."""
        target = Path(path)
        self._write_json(target, brief.to_dict())
        return target

    def import_brand(self, path: PathLike) -> BrandGuidelines:
        """Load brand guidelines from a JSON file and store them."""
        brand = load_brand_guidelines(path)
        self.save_brand(brand)
        return brand

    def export_brand(self, brand: BrandGuidelines, path: PathLike) -> Path:
        """Write brand guidelines to a JSON file outside the store."""
        target = Path(path)
        self._write_json(target, brand.to_dict())
        return target

    def _read_json(self, path: Path) -> Any:
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"Could not read {path.name}: {exc}") from exc

    def _write_json(self, path: Path, payload: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(payload, indent=2, ensure_ascii=False)
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(text + "\n", encoding="utf-8")
        os.replace(temporary, path)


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
