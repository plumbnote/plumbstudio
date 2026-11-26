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
from .generator import generate_drafts, run_guideline_checks, DEFAULT_CHANNELS
from .queue import EditorialQueue
from .scheduler import SchedulingAdapter, LocalSchedulingAdapter
from .brief_store import BriefStore
from .providers import ProviderConfig, load_providers, list_providers, get_provider, generate_channel_copy_ai
from .cli import main

__version__ = "1.0.0"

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
    "run_guideline_checks",
    "DEFAULT_CHANNELS",
    "EditorialQueue",
    "SchedulingAdapter",
    "LocalSchedulingAdapter",
    "BriefStore",
    "ProviderConfig",
    "load_providers",
    "list_providers",
    "get_provider",
    "generate_channel_copy_ai",
    "main",
]