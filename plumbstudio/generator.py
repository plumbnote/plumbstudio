"""Channel-specific draft generation with automated guideline checks."""

from pathlib import Path
from typing import List, Optional, Tuple, Union
from .models import Brief, DraftItem, Revision, GuidelineCheck


DEFAULT_CHANNELS = ["Email", "Social", "LinkedIn", "Blog"]


def generate_drafts(
    brief: Brief,
    channels: Optional[List[str]] = None,
    use_ai: bool = False,
    provider_name: Optional[str] = None,
    providers_path: Optional[Union[str, Path]] = None,
) -> List[DraftItem]:
    """
    Generate channel-specific drafts from a brief.

    Args:
        brief: The product brief containing product, benefit, cta, audience, etc.
        channels: Optional list of channels to generate. Defaults to Email and Social.
        use_ai: When True, attempt AI generation via ~/.plumbnote/providers.json
            with automatic fallback to local templates.
        provider_name: Optional PlumbCenter provider name override.
        providers_path: Optional custom providers.json path.

    Returns:
        List of DraftItem objects, each with an initial revision and guideline checks.
    """
    if channels is None:
        channels = ["Email", "Social"]

    drafts = []
    for channel in channels:
        if use_ai:
            from .providers import generate_channel_copy_ai

            body, subject = generate_channel_copy_ai(
                brief,
                channel,
                provider=provider_name,
                path=providers_path,
            )
        else:
            body, subject = _generate_channel_copy(brief, channel)

        checks = run_guideline_checks(brief, channel, body, subject)

        revision = Revision(
            version=1,
            body=body,
            subject=subject,
            author="generator",
            note="Initial draft generated from brief",
            checks=checks,
        )

        draft = DraftItem(
            brief_id=brief.brief_id,
            channel=channel,
            status="awaiting_review",
            revisions=[revision],
        )
        drafts.append(draft)

    return drafts


def _generate_channel_copy(brief: Brief, channel: str) -> Tuple[str, Optional[str]]:
    """Generate copy for a specific channel."""
    product = brief.product
    benefit = brief.benefit
    cta = brief.cta
    audience = brief.audience
    product_facts = brief.product_facts
    audience_notes = brief.audience_notes
    brand_voice = brief.brand.voice if brief.brand else ""

    # Build context string for richer copy
    facts_str = " ".join(product_facts) if product_facts else ""
    context = f"{facts_str} {audience_notes}".strip()

    if channel == "Email":
        subject = f"Meet {product}"
        body = f"Meet {product}. {benefit} {cta}"
        if context:
            body = f"{body} {context}"

    elif channel == "Social":
        subject = None
        body = f"{audience}: {benefit} Discover {product}. {cta}"
        if context:
            body = f"{body} {context}"

    elif channel == "LinkedIn":
        subject = None
        body = f"{audience}, {benefit} Learn more about {product}. {cta}"
        if brand_voice:
            body = f"[{brand_voice}] {body}"
        if context:
            body = f"{body} {context}"

    elif channel == "Blog":
        subject = f"Introducing {product}: {benefit}"
        body = f"# {subject}\n\n{benefit}\n\n{cta}"
        if product_facts:
            body += "\n\n**Key features:**\n" + "\n".join(f"- {fact}" for fact in product_facts)
        if audience_notes:
            body += f"\n\n**Perfect for:** {audience_notes}"

    else:
        subject = None
        body = f"{product}: {benefit} {cta}"

    return body, subject


def run_guideline_checks(
    brief: Brief,
    channel: str,
    body: str,
    subject: Optional[str] = None,
) -> List[GuidelineCheck]:
    """Run automated editorial guideline checks on generated copy."""
    checks = []

    # Check 1: Banned terms
    banned_terms = brief.brand.banned_terms if brief.brand else []
    if brief.editorial_guidelines:
        # Could parse additional banned terms from editorial guidelines
        pass

    found_banned = [term for term in banned_terms if term.lower() in body.lower()]
    if found_banned:
        checks.append(GuidelineCheck(
            rule="banned_terms",
            passed=False,
            detail=f"Found banned terms: {', '.join(found_banned)}"
        ))
    else:
        checks.append(GuidelineCheck(
            rule="banned_terms",
            passed=True,
            detail="No banned terms found"
        ))

    # Check 2: Channel max length
    max_lengths = brief.brand.channel_max_lengths if brief.brand else {}
    max_len = max_lengths.get(channel, 280 if channel == "Social" else 2000)
    total_text = f"{subject or ''} {body}".strip()
    if len(total_text) > max_len:
        checks.append(GuidelineCheck(
            rule="max_length",
            passed=False,
            detail=f"Length {len(total_text)} exceeds limit of {max_len} for {channel}"
        ))
    else:
        checks.append(GuidelineCheck(
            rule="max_length",
            passed=True,
            detail=f"Length {len(total_text)} within limit of {max_len}"
        ))

    # Check 3: Required CTA mention
    cta_present = brief.cta.lower() in body.lower()
    checks.append(GuidelineCheck(
        rule="required_cta",
        passed=cta_present,
        detail=f"CTA '{brief.cta}' {'found' if cta_present else 'missing'} in body"
    ))

    # Check 4: Required product mention
    product_present = brief.product.lower() in body.lower()
    checks.append(GuidelineCheck(
        rule="required_product",
        passed=product_present,
        detail=f"Product '{brief.product}' {'found' if product_present else 'missing'} in body"
    ))

    # Check 5: Required audience mention (for Social)
    if channel == "Social":
        audience_present = brief.audience.lower() in body.lower()
        checks.append(GuidelineCheck(
            rule="required_audience",
            passed=audience_present,
            detail=f"Audience '{brief.audience}' {'found' if audience_present else 'missing'} in body"
        ))

    return checks


_run_guideline_checks = run_guideline_checks