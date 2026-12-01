"""PlumbStudio - A draft and approval workflow for marketing teams."""

# Defined before the submodule imports so they can read it during import.
__version__ = "1.1.0"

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
from .scheduler import SchedulingAdapter, LocalSchedulingAdapter, format_schedules_ics
from .brief_store import BriefStore
from .presets import BrandPreset, PresetManager, builtin_presets
from .readability import ReadabilityStats, analyze_text
from .scorecard import CampaignScorecard, compute_campaign_scorecard
from .ab_variants import VariantScore, score_variant, compare_ab_variants
from .hygiene import HygieneIssue, validate_copy_hygiene, apply_hygiene_fixes
from .backup import export_workspace_backup, validate_backup_archive, restore_workspace_backup
from .search import SearchHit, search_workspace
from .checklist import ChecklistItem, ReviewChecklistStore
from .exporter import (
    export_campaign_html,
    export_campaign_markdown,
    write_campaign_html,
    write_campaign_markdown,
)
from .providers import ProviderConfig, load_providers, list_providers, get_provider, generate_channel_copy_ai
from .settings_sync import default_settings_path, load_shared_settings, load_shared_theme, save_shared_theme
from .templates import (
    STARTER_TEMPLATES,
    get_starter_template,
    list_starter_templates,
    populate_sample_workspace,
)
from .cli import main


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