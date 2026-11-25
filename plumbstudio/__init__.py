"""PlumbStudio - A draft and approval workflow for marketing teams."""

from .models import (
    BrandGuidelines,
    Brief,
    GuidelineCheck,
    Revision,
    ReviewNote,
    DraftItem,
    ScheduleRecord,
)
from .importer import load_brief, load_brand_guidelines
from .generator import generate_drafts, DEFAULT_CHANNELS
from .queue import EditorialQueue
from .scheduler import SchedulingAdapter, LocalSchedulingAdapter
from .cli import main

__version__ = "0.1.0"

__all__ = [
    "BrandGuidelines",
    "Brief",
    "GuidelineCheck",
    "Revision",
    "ReviewNote",
    "DraftItem",
    "ScheduleRecord",
    "load_brief",
    "load_brand_guidelines",
    "generate_drafts",
    "DEFAULT_CHANNELS",
    "EditorialQueue",
    "SchedulingAdapter",
    "LocalSchedulingAdapter",
    "main",
]