"""Import and validate briefs and brand guidelines from JSON files or dicts."""

import json
from pathlib import Path
from typing import Any, Dict, Union

from .models import Brief, BrandGuidelines


REQUIRED_BRIEF_FIELDS = ["product", "benefit", "cta", "audience"]

_BRIEF_TYPES = {
    "brief_id": str, "product": str, "benefit": str, "cta": str, "audience": str,
    "product_facts": list, "audience_notes": str, "editorial_guidelines": str, "brand": dict,
    "brand_id": str,
}
_BRAND_TYPES = {"voice": str, "editorial_guidelines": str, "banned_terms": list, "channel_max_lengths": dict}
_TYPE_NAMES = {str: "text", list: "a list of text", dict: "an object"}


def _checked(data: Any, types: Dict[str, type], what: str) -> Dict[str, Any]:
    """Return a copy of ``data`` or raise ValueError naming the first field of the wrong type.

    A string where a list belongs would otherwise be split into single letters.
    """
    if not isinstance(data, dict):
        raise ValueError(f"{what} must be a JSON object, not {type(data).__name__}")
    unknown = sorted(set(data) - set(types))
    if unknown:
        raise ValueError(f"{what} has unknown field(s): {', '.join(unknown)}")
    for key, value in data.items():
        expected = types[key]
        if value is None and key == "brand":
            continue
        if not isinstance(value, expected) or (
            expected is list and not all(isinstance(item, str) for item in value)
        ):
            raise ValueError(f"{what} field '{key}' must be {_TYPE_NAMES[expected]}, not {type(value).__name__}")
    limits = data.get("channel_max_lengths") or {}
    for channel, limit in limits.items():
        if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
            raise ValueError(f"{what} field 'channel_max_lengths' needs a positive whole number for {channel!r}")
    return dict(data)


def load_brief(source: Union[str, Path, Dict[str, Any]]) -> Brief:
    """
    Load and validate a brief from a JSON file path or a dict.

    Args:
        source: Path to JSON file or a dict containing brief data.

    Returns:
        A validated Brief object.

    Raises:
        ValueError: If required fields are missing or a field has the wrong type.
    """
    if isinstance(source, (str, Path)):
        path = Path(source)
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = source

    data = _checked(data, _BRIEF_TYPES, "Brief")
    if data.get("brand") is not None:
        data["brand"] = _checked(data["brand"], _BRAND_TYPES, "Brief brand")
    # Validate required fields
    missing = [field for field in REQUIRED_BRIEF_FIELDS if not data.get(field)]
    if missing:
        raise ValueError(f"Missing required brief fields: {', '.join(missing)}")

    return Brief.from_dict(data)


def load_brand_guidelines(source: Union[str, Path, Dict[str, Any]]) -> BrandGuidelines:
    """
    Load brand guidelines from a JSON file path or a dict.

    Args:
        source: Path to JSON file or a dict containing brand guidelines.

    Returns:
        A BrandGuidelines object.
    """
    if isinstance(source, (str, Path)):
        path = Path(source)
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = source

    return BrandGuidelines.from_dict(_checked(data, _BRAND_TYPES, "Brand guidelines"))