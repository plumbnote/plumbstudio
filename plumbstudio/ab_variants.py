"""A/B copy variant scoring and side-by-side comparison."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

from .models import Brief
from .readability import analyze_text

CHANNEL_DEFAULT_LIMITS = {
    "Social": 280,
    "LinkedIn": 1300,
    "Email": 2000,
    "Blog": 4000,
}


@dataclass
class VariantScore:
    """Scoring breakdown for a single copy variant."""

    label: str
    words: int
    characters: int
    flesch_score: float
    grade_label: str
    has_cta: bool
    has_product: bool
    within_limit: bool
    overall_score: int

    def summary(self) -> str:
        flags = []
        flags.append("CTA ✓" if self.has_cta else "CTA ○")
        flags.append("Product ✓" if self.has_product else "Product ○")
        flags.append("Length ✓" if self.within_limit else "Length ✗")
        return (
            f"Variant {self.label}: {self.overall_score}/100 · "
            f"{self.words}w ({self.characters} chars) · "
            f"Readability {self.flesch_score:.0f} ({self.grade_label}) · "
            + " · ".join(flags)
        )


def score_variant(
    label: str,
    body: str,
    channel: str = "Email",
    brief: Optional[Brief] = None,
    max_length: Optional[int] = None,
) -> VariantScore:
    """Score a copy variant across readability, CTA/product presence, and channel length."""
    text = (body or "").strip()
    stats = analyze_text(text)

    limit = max_length
    if limit is None and brief and brief.brand and channel in brief.brand.channel_max_lengths:
        limit = brief.brand.channel_max_lengths[channel]
    if limit is None:
        limit = CHANNEL_DEFAULT_LIMITS.get(channel, 2000)

    within_limit = 0 < stats.characters <= limit
    has_cta = bool(brief and brief.cta and brief.cta.lower() in text.lower()) if brief else bool(text)
    has_product = bool(brief and brief.product and brief.product.lower() in text.lower()) if brief else bool(text)

    if stats.words == 0:
        overall = 0
    else:
        readability_pts = min(40.0, (stats.flesch_score / 100.0) * 40.0)
        cta_pts = 25.0 if has_cta else 0.0
        product_pts = 20.0 if has_product else 0.0
        length_pts = 15.0 if within_limit else 0.0
        overall = int(round(readability_pts + cta_pts + product_pts + length_pts))

    return VariantScore(
        label=label,
        words=stats.words,
        characters=stats.characters,
        flesch_score=stats.flesch_score,
        grade_label=stats.grade_label,
        has_cta=has_cta,
        has_product=has_product,
        within_limit=within_limit,
        overall_score=max(0, min(100, overall)),
    )


def compare_ab_variants(
    body_a: str,
    body_b: str,
    channel: str = "Email",
    brief: Optional[Brief] = None,
    max_length: Optional[int] = None,
) -> Tuple[VariantScore, VariantScore, str, str]:
    """Compare Variant A vs Variant B and return (score_a, score_b, winner, summary)."""
    score_a = score_variant("A", body_a, channel=channel, brief=brief, max_length=max_length)
    score_b = score_variant("B", body_b, channel=channel, brief=brief, max_length=max_length)

    if score_a.overall_score > score_b.overall_score:
        winner = "A"
        summary = f"Winner: Variant A ({score_a.overall_score} vs {score_b.overall_score})"
    elif score_b.overall_score > score_a.overall_score:
        winner = "B"
        summary = f"Winner: Variant B ({score_b.overall_score} vs {score_a.overall_score})"
    else:
        winner = "Tie"
        summary = f"Tie ({score_a.overall_score} vs {score_b.overall_score})"

    return score_a, score_b, winner, summary
