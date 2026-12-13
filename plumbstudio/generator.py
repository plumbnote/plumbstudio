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
    ai_failures: Optional[dict] = None,
) -> List[DraftItem]:
    """
    Generate channel-specific drafts from a brief.

    Args:
        brief: The product brief containing product, benefit, cta, audience, etc.
        channels: Optional list of channels to generate. Defaults to DEFAULT_CHANNELS (all four).
        use_ai: When True, attempt AI generation via ~/.plumbnote/providers.json
            with automatic fallback to local templates.
        provider_name: Optional PlumbCenter provider name override.
        providers_path: Optional custom providers.json path.
        ai_failures: Optional dict that receives ``{channel: reason}`` for every
            channel where AI copy was unavailable and the template was used.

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
                failures=ai_failures,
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
            brand_id=brief.brand_id,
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
        limit = channel_max_length(brief, "Social")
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


# Typographic quotes and dashes are folded to plain ones on both the copy and the
# brief, so "SOC2" / "SOC 2", "money-back" / "money back" and curly quotes compare equal.
_QUOTE_CHARS = str.maketrans({"“": '"', "”": '"', "„": '"', "«": '"', "»": '"', "‘": "'", "’": "'", "‚": "'",
                              "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-"})
_DASH_RE = re.compile(r"-+")
# Claims a reviewer must be able to trace to the brief. Kept deliberately short:
# each pattern is a kind of statement that is false unless someone supplied it.
_CLAIM_RE = re.compile(
    r"\b(?:certified|certifications?|accredited|compliant|compliance|iso[\s-]?\d+|soc[\s-]?[123]|hipaa|gdpr|fda|"
    r"patented|patent[\s-]?pending|"
    r"award[\s-]?winning|awards?|best[\s-]?selling|top[\s-]?rated|market[\s-]?leading|"
    r"(?:market|industry|category|world|global)[\s-]?leader|"
    r"world'?s (?:first|best|leading|fastest|only)|number[\s-]?(?:one|1)|no\.?[\s-]?1|"
    r"guaranteed?|risk[\s-]?free|money[\s-]?back|clinically|scientifically|proven|doctor[\s-]?recommended|"
    r"trusted by|loved by|used by|recommended by|endorsed by|featured (?:in|on|by)|as seen (?:in|on)|"
    r"gartner|forrester|forbes|"
    r"customers (?:say|love)|testimonials?|(?:five|5)[\s-]?stars?|rated|"
    r"twice as|(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty|"
    r"sixty|seventy|eighty|ninety|hundred|thousand|million)[\s-]?(?:times|fold|percent)|"
    r"in half(?!\s+an?\b)|half the (?:cost|price|time|effort|work|size)|(?:double|triple|quadruple)s?[\s-]+(?:your|the|its|their|our|in)|"
    r"(?:hundreds|thousands|millions|billions) of)\b"
    r"|#[\s-]?1\b",
    re.IGNORECASE,
)
_NUMBER_RE = re.compile(
    r"(?P<cur>[$€£])?\s?(?P<num>\d+(?:[.,]\d+)*)(?P<suf>\s?%|\s?[x×](?![a-z])|[km]\b)?(?P<tail>(?:\s[a-z']+){0,3})",
    re.IGNORECASE,
)
_QUOTE_RE = re.compile(r"\"([^\"]{15,})\"|(?<!\w)'([^']{15,})'(?!\w)")
_UNIT_WORDS = {"dollar": "$", "usd": "$", "euro": "€", "eur": "€", "pound": "£", "gbp": "£",
               "percent": "%", "pct": "%", "time": "x", "×": "x"}
# A number followed by one of these says nothing about a unit ("20 of our users").
_NO_UNIT = {"of", "to", "and", "or", "in", "for", "on", "at", "a", "an", "the", "is", "are", "was",
            "with", "by", "from", "as", "that", "this", "it", "we", "you", "your", "our", "but", "so"}


def _clean(text: object) -> str:
    """Plain quotes, plain hyphens and single spaces; case kept so findings read like the copy."""
    return " ".join(str(text or "").translate(_QUOTE_CHARS).split())


def _words(text: str) -> str:
    return " ".join(_DASH_RE.sub(" ", text).split())


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9#]", "", text.lower())


def _number_facts(text: str):
    """Yield (shown, digits, symbol unit or "", following words, first following word as written)."""
    for match in _NUMBER_RE.finditer(text):
        digits = match.group("num").replace(",", "")
        raw = match.group("tail").split()
        tail = [w.lower().rstrip("s") if len(w) > 3 else w.lower() for w in raw]
        symbol = match.group("cur") or (match.group("suf") or "").strip().lower()
        if not symbol and tail and tail[0] in _UNIT_WORDS:
            symbol = _UNIT_WORDS[tail[0]]
        shown = f"{match.group('cur') or ''}{match.group('num')}{match.group('suf') or ''}".strip()
        yield shown, digits, _UNIT_WORDS.get(symbol, symbol), tail, (raw[0] if raw else "")


def _brief_source_text(brief: Brief) -> str:
    """Everything the user stated as fact."""
    parts = [brief.product, brief.benefit, brief.cta, brief.audience, brief.audience_notes]
    parts.extend(str(f) for f in brief.product_facts)
    return _clean(" ".join(parts))


def find_unsupported_claims(brief: Brief, text: str) -> List[str]:
    """Return figures, claim phrases and quoted passages in ``text`` that the brief does not contain.

    A figure is supported when the brief has the same number with the same unit
    ("20 users" does not support "20%" or "20 hospitals"); a bare number only
    needs the number. Claim phrases match whole words. Quoted passages of 15+
    characters must appear in the brief.

    shortcut: lexical match only. It cannot judge paraphrased or subjective claims
    ("the safest choice"), numbers written as words outside the listed patterns, or
    names of awards and publications it does not list; upgrade to a reviewed claim
    list per brand if that matters.
    """
    source, copy = _brief_source_text(brief), _clean(text)
    found: List[str] = []

    def add(item: str) -> None:
        if item and item.lower() not in (f.lower() for f in found):
            found.append(item)

    source_claims = {_key(m.group(0)) for m in _CLAIM_RE.finditer(source)}
    # Claims are removed before counting numbers, so "SOC 2" is not also read as the figure 2.
    source_facts = list(_number_facts(_words(_CLAIM_RE.sub(" ", source))))
    for shown, digits, symbol, tail, raw in _number_facts(_words(_CLAIM_RE.sub(" ", copy))):
        same_number = [fact for fact in source_facts if fact[1] == digits]
        if symbol:
            supported = any(fact[2] == symbol for fact in same_number)
        elif not tail or tail[0] in _NO_UNIT:
            # "1." list numbering and other lone single digits are not figures.
            supported = bool(same_number) or len(digits) == 1
        else:
            supported = any(set(tail[:2]) & set(fact[3]) for fact in same_number)
            shown = f"{shown} {raw}"
        if not supported:
            add(shown)
    for match in _CLAIM_RE.finditer(copy):
        if _key(match.group(0)) not in source_claims:
            add(match.group(0))
    lowered_source = _words(source).lower()
    for match in _QUOTE_RE.finditer(copy):
        quoted = _words(match.group(1) or match.group(2)).lower().strip(" ,.!?")
        if quoted not in lowered_source:
            add("quoted text")
    return found


def find_banned_terms(terms: List[str], text: str) -> List[str]:
    """Banned terms used in ``text`` as whole words or phrases, ignoring case ("ass" is not in "class").

    Simple word forms count too: "guarantee" also matches "guaranteed" and "guarantees".
    """
    return [
        term for term in terms
        if term.strip() and re.search(rf"(?<!\w){re.escape(term.strip())}(?:s|es|d|ed|ing)?(?!\w)", text, re.IGNORECASE)
    ]


def channel_max_length(brief: Brief, channel: str) -> int:
    """The brand's character limit for a channel (Social 280, others 2000 by default)."""
    limits = brief.brand.channel_max_lengths if brief.brand else {}
    return limits.get(channel, 280 if channel == "Social" else 2000)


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
    found_banned = find_banned_terms(banned_terms, f"{subject or ''}\n{body}")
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
    max_len = channel_max_length(brief, channel)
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
            + ". Remove it from the copy, or add the fact to the brief and generate new drafts"
            if unsupported
            else "No figures or claims beyond the brief"
        ),
    ))

    return checks
