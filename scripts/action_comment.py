"""Post or update one PlumbStudio report comment on the current pull request (used by action.yml).

Standard library only. Needs `pull-requests: write`; on pull requests from forks the token is
read-only, so it prints a warning and exits 0 instead of failing the job.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, Optional

API = "https://api.github.com"


def marker(key: str) -> str:
    safe = re.sub(r"[^\w.-]", "_", str(key))
    return f"<!-- plumbstudio-report:{safe} -->"


def _request(method: str, url: str, token: str, body: Optional[Dict[str, Any]] = None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "plumbstudio-action",
        **({"Content-Type": "application/json"} if data else {}),
    })
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read() or b"null")
    except urllib.error.HTTPError as exc:
        return exc.code, None


def upsert_comment(token: str, repo: str, number: int, body: str, key: str = "default",
                   request: Callable = _request, api: str = API) -> Dict[str, Any]:
    """Update the comment that starts with this key's marker, or post a new one."""
    tag = marker(key)
    text = f"{tag}\n{body}"[:65_000]
    existing = None
    for page in range(1, 11):
        status, comments = request("GET", f"{api}/repos/{repo}/issues/{number}/comments?per_page=100&page={page}", token)
        if status != 200:
            return {"ok": False, "status": status}
        existing = next((c for c in comments if str(c.get("body") or "").startswith(tag)), None)
        if existing or len(comments) < 100:
            break
    if existing:
        status, _ = request("PATCH", f"{api}/repos/{repo}/issues/comments/{existing['id']}", token, {"body": text})
    else:
        status, _ = request("POST", f"{api}/repos/{repo}/issues/{number}/comments", token, {"body": text})
    return {"ok": status in (200, 201), "status": status, "updated": existing is not None}


def main(argv) -> int:
    report_path, key = argv[0], (argv[1] if len(argv) > 1 else "default")
    try:
        with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as handle:
            number = (json.load(handle).get("pull_request") or {}).get("number")
        if not number:
            print("PlumbStudio: not a pull request event; skipping the comment.")
            return 0
        with open(report_path, encoding="utf-8") as handle:
            body = handle.read()
        result = upsert_comment(os.environ["GITHUB_TOKEN"], os.environ["GITHUB_REPOSITORY"], number, body, key)
        if result["ok"]:
            print(f"PlumbStudio: {'updated' if result['updated'] else 'posted'} the report comment on #{number}.")
        else:
            print(f"::warning title=PlumbStudio::Could not comment on the pull request (HTTP {result['status']}). "
                  'Grant "pull-requests: write", or ignore this on pull requests from forks.')
    except (OSError, KeyError, ValueError) as exc:
        print(f"::warning title=PlumbStudio::Could not comment on the pull request: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
