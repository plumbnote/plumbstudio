"""Import and validate briefs and brand guidelines from JSON files or dicts."""

import json
from pathlib import Path
from typing import Union, Optional, Dict, Any

from .models import Brief, BrandGuidelines


REQUIRED_BRIEF_FIELDS = ["product", "benefit", "cta", "audience"]


def load_brief(source: Union[str, Path, Dict[str, Any]]) -> Brief:
    """
    Load and validate a brief from a JSON file path or a dict.

    Args:
        source: Path to JSON file or a dict containing brief data.

    Returns:
        A validated Brief object.

    Raises:
        ValueError: If required fields are missing.
    """
    if isinstance(source, (str, Path)):
        path = Path(source)
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = source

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

    return BrandGuidelines.from_dict(data)