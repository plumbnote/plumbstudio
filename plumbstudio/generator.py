"""Channel-specific draft generation with automated guideline checks."""

import re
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


def _sentence(text: str) -> str:
    """Trim and end with punctuation so joined brief fields read as sentences."""
    text = " ".join(str(text).split())
    return text if not text or text[-1] in ".!?" else text + "."


def _bullets(items: List[str], mark: str = "-") -> str:
    return "\n".join(f"{mark} {' '.join(str(item).split())}" for item in items if str(item).strip())


def _generate_channel_copy(brief: Brief, channel: str) -> Tuple[str, Optional[str]]:
    """Arrange the brief into channel copy.

    Offline templates only place the user's own words: no adjectives, numbers or
    claims are added, so the result is grounded in the brief by construction.
    Brand voice is not applied here (that takes a writer or the AI option).
    """
    product = " ".join(brief.product.split())
    benefit = _sentence(brief.benefit)
    cta = _sentence(brief.cta)
    audience = " ".join(brief.audience.split())
    facts = [f for f in brief.product_facts if str(f).strip()]
    notes = _sentence(brief.audience_notes)

    if channel == "Email":
        subject = f"Meet {product}"
        parts = [f"Meet {product}. {benefit}"]
        if facts:
            parts.append("What you get:\n" + _bullets(facts))
        parts.append(cta)
        body = "\n\n".join(parts)

    elif channel == "Social":
        subject = None
        body = f"{audience}: {benefit} Discover {product}. {cta}"
        # Add facts only while the post still fits the channel limit.
        limits = brief.brand.channel_max_lengths if brief.brand else {}
        limit = limits.get("Social", 280)
        for fact in facts:
            longer = f"{body} {_sentence(fact)}"
            if len(longer) > limit:
                break
            body = longer

    elif channel == "LinkedIn":
        subject = None
        parts = [f"{audience}: {benefit}"]
        if facts:
            parts.append(f"{product} in brief:\n" + _bullets(facts))
        else:
            parts.append(f"Learn more about {product}.")
        parts.append(cta)
        body = "\n\n".join(parts)

    elif channel == "Blog":
        subject = f"Introducing {product}: {benefit.rstrip('.!?')}"
        parts = [f"# {subject}", benefit]
        if facts:
            parts.append("## Key features\n\n" + _bullets(facts))
        if notes:
            parts.append(f"## Who it's for\n\n{notes}")
        parts.append(cta)
        body = "\n\n".join(parts)

    else:
        subject = None
        body = f"{product}: {benefit} {cta}"

    return body, subject


_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*(\s?%|x\b|×)?")
# Claims a reviewer must be able to trace to the brief. Kept deliberately short:
# each pattern is a kind of statement that is false unless someone supplied it.
_CLAIM_RE = re.compile(
    r"\b(?:certified|certification|accredited|compliant|compliance|iso\s?\d+|soc\s?[12]|hipaa|gdpr|"
    r"fda|patented|patent[- ]pending|"
    r"award[- ]winning|awards?|best[- ]selling|number one|top[- ]rated|market[- ]leading|"
    r"world'?s (?:first|best|leading)|"
    r"guaranteed?|risk[- ]free|money[- ]back|clinically|scientifically|proven|"
    r"doctor[- ]recommended|"
    r"trusted by|loved by|customers (?:say|love)|testimonials?|five[- ]star|rated)\b"
    r"|#\s?1\b",
    re.IGNORECASE,
)
_QUOTE_RE = re.compile(r"[\"“][^\"”\n]{15,}[\"”]\s*[-–—]\s*\w+")


def _brief_source_text(brief: Brief) -> str:
    """Everything the user stated as fact, lower-cased with single spaces."""
    parts = [brief.product, brief.benefit, brief.cta, brief.audience, brief.audience_notes]
    parts.extend(str(f) for f in brief.product_facts)
    return " ".join(" ".join(parts).lower().split())


def find_unsupported_claims(brief: Brief, text: str) -> List[str]:
    """Return numbers, claim words and attributed quotes in ``text`` that the brief does not contain.

    shortcut: lexical match only, it cannot judge paraphrased claims ("the safest");
    upgrade to a reviewed claim list per brand if that matters.
    """
    source = _brief_source_text(brief)
    source_numbers = {m.group(0).strip() for m in _NUMBER_RE.finditer(source)}
    source_digits = {re.sub(r"[^\d.,]", "", n) for n in source_numbers}
    found: List[str] = []

    def add(item: str) -> None:
        item = " ".join(item.split())
        if item and item.lower() not in (f.lower() for f in found):
            found.append(item)

    for match in _NUMBER_RE.finditer(text or ""):
        token = match.group(0).strip()
        digits = re.sub(r"[^\d.,]", "", token)
        if digits in source_digits:
            continue
        if len(digits) == 1 and not match.group(1):
            continue  # "3 steps", list numbering: not a figure worth blocking on
        add(token)
    for match in _CLAIM_RE.finditer(text or ""):
        if " ".join(match.group(0).lower().split()) not in source:
            add(match.group(0))
    for match in _QUOTE_RE.finditer(text or ""):
        if " ".join(match.group(0).lower().split()) not in source:
            add("attributed quote")
    return found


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

    # Check 6: nothing stated as fact that the brief does not contain
    unsupported = find_unsupported_claims(brief, f"{subject or ''}\n{body}")
    checks.append(GuidelineCheck(
        rule="unsupported_claims",
        passed=not unsupported,
        detail=(
            "Not in the brief: " + ", ".join(unsupported[:8])
            + ". Add the fact to the brief or remove it from the copy"
            if unsupported
            else "No figures or claims beyond the brief"
        ),
    ))

    return checks


_run_guideline_checks = run_guideline_checks