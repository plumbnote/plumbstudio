"""Built-in starter brief templates and sample workspace seeder for onboarding."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from .generator import generate_drafts
from .models import Brief
from .queue import EditorialQueue
from .scheduler import LocalSchedulingAdapter

# Shown wherever the approver appears, so sample approvals never look like a real sign-off.
SAMPLE_REVIEWER = "Sample data (not a real reviewer)"

STARTER_TEMPLATES: List[Dict[str, Any]] = [
    {
        "id": "field-notes-demo",
        "title": "Field Notes Kit (Demo)",
        "description": "Pocket notebook campaign matching the PlumbStudio demo fixture.",
        "brief": {
            "product": "Field Notes Kit",
            "audience": "Field teams",
            "benefit": "Capture site observations in one pocket notebook.",
            "cta": "Preview the field guide.",
            "product_facts": [
                "Weather-resistant cover and grid pages",
                "Fits standard utility pockets",
            ],
            "audience_notes": "Technicians and engineers visiting multiple job sites daily.",
            "editorial_guidelines": "Keep copy concise, practical, and grounded in real workflows.",
            "brand": {
                "voice": "Practical and direct",
                "editorial_guidelines": "Lead with the concrete workflow benefit.",
                "banned_terms": ["guaranteed", "revolutionary"],
                "channel_max_lengths": {"Email": 2000, "Social": 280, "LinkedIn": 1200, "Blog": 4000},
            },
        },
    },
    {
        "id": "saas-launch",
        "title": "SaaS Feature Launch",
        "description": "B2B product announcement across Email, Social, LinkedIn, and Blog.",
        "brief": {
            "product": "PulseGrid Analytics",
            "audience": "Operations leaders",
            "benefit": "Spot SLA bottlenecks across every region in real time.",
            "cta": "Start a 14-day team trial.",
            "product_facts": [
                "Sub-second anomaly alerts",
                "Zero-code CSV and warehouse connectors",
                "Per-region dashboards for every team lead",
            ],
            "audience_notes": "VP Ops and team leads tired of manual weekly spreadsheets.",
            "editorial_guidelines": "Use active verbs; cite specific capabilities without hype.",
            "brand": {
                "voice": "Confident, crisp, and analytical",
                "editorial_guidelines": "Avoid jargon and vague superlatives.",
                "banned_terms": ["synergy", "disruptive", "magic"],
                "channel_max_lengths": {"Email": 2000, "Social": 280, "LinkedIn": 1200, "Blog": 4000},
            },
        },
    },
    {
        "id": "seasonal-campaign",
        "title": "Seasonal Retail Campaign",
        "description": "Consumer product drop with clear value proposition and social limits.",
        "brief": {
            "product": "TrailBrew Thermal Flask",
            "audience": "Weekend hikers",
            "benefit": "Keep pour-over coffee piping hot for 18 hours on the ridge.",
            "cta": "Shop the autumn edition.",
            "product_facts": [
                "Double-wall vacuum-insulated stainless steel",
                "Leak-proof twist-pour lid",
            ],
            "audience_notes": "Outdoor enthusiasts packing light for crisp morning starts.",
            "editorial_guidelines": "Warm, vivid, and uncluttered.",
            "brand": {
                "voice": "Warm, outdoorsy, and inviting",
                "editorial_guidelines": "Focus on sensory details and durability.",
                "banned_terms": ["cheap", "unbelievable"],
                "channel_max_lengths": {"Email": 1800, "Social": 260, "LinkedIn": 1000, "Blog": 3500},
            },
        },
    },
]


def list_starter_templates() -> List[Dict[str, Any]]:
    """Return deep copies of all built-in starter templates."""
    return [deepcopy(t) for t in STARTER_TEMPLATES]


def get_starter_template(template_id: str) -> Optional[Dict[str, Any]]:
    """Return a single starter template by id, or None if unknown."""
    for tpl in STARTER_TEMPLATES:
        if tpl["id"] == template_id:
            return deepcopy(tpl)
    return None


def populate_sample_workspace(
    queue: EditorialQueue,
    scheduler: Optional[LocalSchedulingAdapter] = None,
    template_id: str = "field-notes-demo",
) -> Tuple[Brief, int, int]:
    """Seed a workspace with a starter brief, generated drafts, one approval, and optional schedule.

    Returns (brief, drafts_created, schedules_created).
    """
    tpl = get_starter_template(template_id) or list_starter_templates()[0]
    brief_data = deepcopy(tpl["brief"])
    brief = Brief.from_dict(brief_data)
    drafts = generate_drafts(brief, channels=["Email", "Social", "LinkedIn"])
    queue.enqueue(drafts)

    schedules_created = 0
    if drafts:
        first = drafts[0]
        queue.approve(first.draft_id, reviewer=SAMPLE_REVIEWER, note="Sample data: approved automatically")
        if scheduler is not None:
            when = (
                (datetime.now(timezone.utc) + timedelta(hours=2))
                .replace(microsecond=0)
                .isoformat()
                .replace("+00:00", "Z")
            )
            scheduler.schedule(first, when)
            queue.save()
            schedules_created = 1

    return brief, len(drafts), schedules_created
