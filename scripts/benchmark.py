"""Measure PlumbStudio on this machine and write docs/BENCHMARK.md (plus the raw numbers as JSON).

    python scripts/benchmark.py              # full run, writes docs/BENCHMARK.md and docs/benchmark/results.json
    python scripts/benchmark.py --quick      # fewer repeats, prints only (used by the tests)

Everything runs offline with the built-in templates; no AI provider is called. Times are wall-clock
(time.perf_counter), reported as the median and the 95th percentile of the repeats.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable, Dict, List

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from plumbstudio import __version__, report  # noqa: E402
from plumbstudio.generator import DEFAULT_CHANNELS, generate_drafts, run_guideline_checks  # noqa: E402
from plumbstudio.importer import load_brief  # noqa: E402
from plumbstudio.queue import open_workspace  # noqa: E402

BRIEF = REPO / "plumbstudio" / "demo_brief.json"


def timed(fn: Callable[[], object], repeats: int) -> Dict[str, float]:
    samples: List[float] = []
    for _ in range(repeats):
        start = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - start) * 1000)
    samples.sort()
    return {"repeats": repeats, "median_ms": round(statistics.median(samples), 3),
            "p95_ms": round(samples[min(len(samples) - 1, int(len(samples) * 0.95))], 3)}


def _subprocess(*args: str, stdin: str = "") -> None:
    env = {**os.environ, "PYTHONPATH": str(REPO), "PLUMBSTUDIO_NO_UPDATE_CHECK": "1"}
    subprocess.run([sys.executable, "-m", "plumbstudio", *args], input=stdin, capture_output=True, text=True,
                   check=True, env=env, cwd=tempfile.gettempdir())


def _os_name() -> str:
    release = platform.release()
    if platform.system() == "Windows" and int(platform.version().split(".")[-1]) >= 22000:
        release = "11"  # platform.release() says "10" for Windows 11 on older Pythons
    return f"{platform.system()} {release} ({platform.version()})"


def run(quick: bool) -> Dict[str, object]:
    n_fast, n_slow = (20, 3) if quick else (500, 15)
    brief = load_brief(BRIEF)
    body = ("Field Notes Kit keeps site observations in one pocket notebook with a weather-resistant cover. "
            "Preview the field guide. ") * 12
    results: Dict[str, Dict[str, float]] = {}
    results["check one revision (2,000-character body)"] = timed(
        lambda: run_guideline_checks(brief, "Email", body[:2000], "Subject"), n_fast)
    results["generate 4 drafts from a brief (templates)"] = timed(
        lambda: generate_drafts(brief, DEFAULT_CHANNELS), n_fast)

    with tempfile.TemporaryDirectory() as tmp:
        queue, scheduler = open_workspace(str(Path(tmp) / "workspace.json"))
        for _ in range(25):
            queue.enqueue(generate_drafts(brief, DEFAULT_CHANNELS))  # 100 drafts
        drafts, schedules = queue.list_drafts(), scheduler.list_schedules()

        def all_formats() -> None:
            data = report.build(drafts, schedules, tmp)
            for render in report.RENDERERS.values():
                render(data)

        results["report, all 4 formats, 100 drafts (in memory)"] = timed(all_formats, max(n_fast // 10, 5))

        demo_dirs = iter(range(10_000))
        results["`plumbstudio demo` end to end (new process)"] = timed(
            lambda: _subprocess("demo", "--out", str(Path(tmp) / f"demo{next(demo_dirs)}")), n_slow)
        handshake = "\n".join(json.dumps(m) for m in (
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "check_copy", "arguments": {
                "text": body[:280], "channel": "Social", "brief_path": str(BRIEF)}}})) + "\n"
        results["MCP server: start, initialize, one check_copy (new process)"] = timed(
            lambda: _subprocess("mcp", stdin=handshake), n_slow)
        results["`plumbstudio --version` (new process: Python start-up floor)"] = timed(
            lambda: _subprocess("--version"), n_slow)

    return {
        "plumbstudio": __version__,
        "date": time.strftime("%Y-%m-%d"),
        "machine": {
            "os": _os_name(),
            "cpu": platform.processor() or platform.machine(),
            "cpu_count": os.cpu_count(),
            "python": f"{platform.python_implementation()} {platform.python_version()}",
        },
        "results": results,
    }


def markdown(data: Dict[str, object]) -> str:
    m = data["machine"]
    rows = "\n".join(f"| {name} | {r['median_ms']:.2f} ms | {r['p95_ms']:.2f} ms | {r['repeats']} |"
                     for name, r in data["results"].items())
    return f"""# Benchmark

How long PlumbStudio (version string {data['plumbstudio']}, the code in this repository) takes for the things you do most, measured on one machine on
{data['date']}. These are real runs of [`scripts/benchmark.py`](../scripts/benchmark.py), not estimates;
the raw numbers are in [`benchmark/results.json`](benchmark/results.json).

| Operation | Median | 95th percentile | Runs |
|---|---|---|---|
{rows}

## Method

- Everything runs offline with the built-in templates. No AI provider is called, so these numbers
  do not include a model's response time (with AI on, generation waits for the provider).
- Each operation is timed with `time.perf_counter` around the whole call, repeated the number of
  times shown; the table gives the median and the 95th percentile.
- In-process rows call the library directly. "New process" rows start `python -m plumbstudio` each
  time, so they include Python start-up and imports; `plumbstudio --version` shows that floor.
- The demo row is the whole sample campaign: four drafts, a review that catches a claim, approval,
  schedules, five export files and a backup check, written to a temporary folder.
- The MCP row starts the server, sends `initialize` and one `check_copy` call over stdin, and waits
  for the process to exit.

## Machine

- OS: {m['os']}
- CPU: {m['cpu']} ({m['cpu_count']} logical cores)
- Python: {m['python']}
- Antivirus and other programs were running as usual; no tuning.

## Run it yourself

```sh
pip install -e .
python scripts/benchmark.py
```

It rewrites this page and `docs/benchmark/results.json` with your machine's numbers.
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--quick", action="store_true", help="Fewer repeats; print the table, write nothing")
    quick = parser.parse_args().quick
    data = run(quick)
    text = markdown(data)
    if quick:
        print(text)
        return 0
    (REPO / "docs" / "benchmark").mkdir(parents=True, exist_ok=True)
    (REPO / "docs" / "benchmark" / "results.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    (REPO / "docs" / "BENCHMARK.md").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
