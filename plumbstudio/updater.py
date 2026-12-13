"""Is a newer PlumbStudio release out? One read-only request to the public GitHub API.

The approach is PlumbCenter's ``plumbcenter/updater.py``, cut down to the version check: an
https GET of ``api.github.com/repos/plumbnote/plumbstudio/releases/latest`` with no token,
no cookies and no query string; redirects may only go to the same host. Nothing about you or
your workspace is sent: only what any HTTP request carries (your IP address, and the headers
``Accept`` and ``User-Agent: plumbstudio-update-check``). Nothing is downloaded or installed.

Turn it off with ``PLUMBSTUDIO_NO_UPDATE_CHECK=1`` or, in the app, Help > Check for updates
on startup.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Optional, Tuple
from urllib.parse import urlsplit

from . import __version__

REPO = "plumbnote/plumbstudio"
API_HOST = "api.github.com"
LATEST_URL = f"https://{API_HOST}/repos/{REPO}/releases/latest"
ENV_OFF = "PLUMBSTUDIO_NO_UPDATE_CHECK"
_UA = "plumbstudio-update-check"
_VER = re.compile(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?")


class UpdateCheckError(Exception):
    pass


@dataclass(frozen=True)
class UpdateInfo:
    current: str
    latest: Optional[str]  # None: no release published
    url: str
    update_available: bool

    @property
    def message(self) -> str:
        if self.latest is None:
            return f"PlumbStudio {self.current}: no release published yet."
        if self.update_available:
            return f"PlumbStudio {self.latest} is available (you have {self.current}): {self.url}"
        return f"PlumbStudio {self.current} is up to date (latest release {self.latest})."


def disabled_by_env() -> bool:
    return os.environ.get(ENV_OFF, "").strip().lower() not in ("", "0", "false", "no")


def parse_version(text: Optional[str]) -> Optional[Tuple[int, int, int]]:
    """'v1.2.3', '1.2', '1.2.3rc1' -> (1, 2, 3); None when there is no number."""
    match = _VER.search(str(text or "").strip().lstrip("vV"))
    return tuple(int(g) if g else 0 for g in match.groups()) if match else None  # type: ignore[return-value]


def is_newer(latest: Optional[str], current: Optional[str]) -> bool:
    a, b = parse_version(latest), parse_version(current)
    return a is not None and b is not None and a > b


class _SameHostRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parts = urlsplit(newurl)
        if parts.scheme != "https" or (parts.hostname or "").lower() != API_HOST:
            raise UpdateCheckError(f"refusing redirect to {parts.hostname or 'unknown host'}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_latest(timeout: float = 5.0) -> Tuple[Optional[str], str]:
    """(latest version or None when no release, its page URL). Raises UpdateCheckError."""
    request = urllib.request.Request(
        LATEST_URL, headers={"Accept": "application/vnd.github+json", "User-Agent": _UA}
    )
    try:
        opener = urllib.request.build_opener(_SameHostRedirect())
        with opener.open(request, timeout=timeout) as response:
            data = json.loads(response.read(2_000_000).decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None, f"https://github.com/{REPO}/releases"
        if exc.code in (403, 429):
            raise UpdateCheckError("GitHub rate limit reached; try again later") from exc
        raise UpdateCheckError(f"GitHub returned HTTP {exc.code}") from exc
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise UpdateCheckError(f"could not reach GitHub: {exc}") from exc
    if not isinstance(data, dict) or not data.get("tag_name"):
        return None, f"https://github.com/{REPO}/releases"
    tag = str(data["tag_name"])
    url = str(data.get("html_url") or f"https://github.com/{REPO}/releases/tag/{tag}")
    return tag.lstrip("vV"), url


def check(current: str = __version__, fetch=fetch_latest) -> UpdateInfo:
    """Compare ``current`` with the latest release. Raises UpdateCheckError when offline."""
    latest, url = fetch()
    return UpdateInfo(current, latest, url, is_newer(latest, current))
