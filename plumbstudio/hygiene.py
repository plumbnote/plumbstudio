"""Channel character-limit and link/UTM hygiene validator with one-click fixes."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Tuple
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from .ab_variants import CHANNEL_DEFAULT_LIMITS

_URL_RE = re.compile(r"https?://[^\s<>)\"']+", re.IGNORECASE)
_MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")


@dataclass
class HygieneIssue:
    """A single channel length, link, UTM, or formatting hygiene issue."""

    code: str
    severity: str
    detail: str
    auto_fixable: bool = True


def _normalize_channel_slug(channel: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (channel or "channel").lower()).strip("_") or "channel"


def validate_copy_hygiene(
    body: str,
    channel: str = "Email",
    max_length: Optional[int] = None,
) -> List[HygieneIssue]:
    """Inspect draft copy for channel length, insecure http:// links, missing UTM tags, and whitespace."""
    text = body or ""
    limit = max_length if max_length is not None else CHANNEL_DEFAULT_LIMITS.get(channel, 2000)
    issues: List[HygieneIssue] = []

    if len(text) > limit:
        issues.append(
            HygieneIssue(
                code="channel_max_length",
                severity="error",
                detail=f"Copy is {len(text)} chars (exceeds {channel} limit of {limit}).",
                auto_fixable=True,
            )
        )

    for match in _URL_RE.finditer(text):
        raw_url = match.group(0).rstrip(".,;:!?")
        parsed = urlparse(raw_url)
        if parsed.scheme.lower() == "http":
            issues.append(
                HygieneIssue(
                    code="insecure_http_link",
                    severity="warning",
                    detail=f"Link uses http:// instead of https:// ({raw_url}).",
                    auto_fixable=True,
                )
            )
        params = dict(parse_qsl(parsed.query, keep_blank_values=True))
        missing_utms = [k for k in ("utm_source", "utm_medium", "utm_campaign") if not params.get(k)]
        if missing_utms:
            issues.append(
                HygieneIssue(
                    code="missing_utm_params",
                    severity="warning",
                    detail=f"Link missing {', '.join(missing_utms)} ({raw_url}).",
                    auto_fixable=True,
                )
            )

    if _MULTI_SPACE_RE.search(text) or text != text.strip():
        issues.append(
            HygieneIssue(
                code="whitespace_hygiene",
                severity="info",
                detail="Copy contains extra leading/trailing or repeated spaces.",
                auto_fixable=True,
            )
        )

    return issues


def apply_hygiene_fixes(
    body: str,
    channel: str = "Email",
    max_length: Optional[int] = None,
    utm_source: str = "plumbstudio",
    utm_campaign: str = "campaign",
) -> Tuple[str, List[str]]:
    """Apply deterministic one-click fixes for links, UTM tags, whitespace, and channel length."""
    text = body or ""
    limit = max_length if max_length is not None else CHANNEL_DEFAULT_LIMITS.get(channel, 2000)
    applied: List[str] = []

    upgraded_http = False
    added_utm = False
    medium = _normalize_channel_slug(channel)

    def _fix_url(match: re.Match) -> str:
        nonlocal upgraded_http, added_utm
        full = match.group(0)
        trailing = ""
        while full and full[-1] in ".,;:!?":
            trailing = full[-1] + trailing
            full = full[:-1]
        parsed = urlparse(full)
        scheme = parsed.scheme
        if scheme.lower() == "http":
            scheme = "https"
            upgraded_http = True
        # Keep the query as an ordered list of pairs so repeated keys
        # (e.g. ?tag=a&tag=b) survive the rewrite.
        pairs = parse_qsl(parsed.query, keep_blank_values=True)
        present = {k for k, v in pairs if v}
        wanted = (
            ("utm_source", utm_source),
            ("utm_medium", medium),
            ("utm_campaign", utm_campaign),
        )
        missing = [(k, v) for k, v in wanted if k not in present]
        if missing:
            added_utm = True
            missing_keys = {k for k, _ in missing}
            pairs = [(k, v) for k, v in pairs if k not in missing_keys] + missing
            new_query = urlencode(pairs)
        else:
            new_query = parsed.query
        rebuilt = urlunparse(
            (scheme, parsed.netloc, parsed.path, parsed.params, new_query, parsed.fragment)
        )
        return rebuilt + trailing

    fixed = _URL_RE.sub(_fix_url, text)
    if upgraded_http:
        applied.append("Upgraded http:// links to https://")
    if added_utm:
        applied.append("Appended missing UTM tracking parameters")

    cleaned_lines = [_MULTI_SPACE_RE.sub(" ", ln).strip() for ln in fixed.splitlines()]
    cleaned = "\n".join(cleaned_lines).strip()
    if cleaned != fixed:
        fixed = cleaned
        applied.append("Normalized whitespace")

    if len(fixed) > limit:
        if limit <= 1:
            fixed = fixed[:limit]
        else:
            fixed = fixed[: limit - 1].rstrip() + "…"
        applied.append(f"Trimmed copy to {limit} chars for {channel}")

    return fixed, applied
