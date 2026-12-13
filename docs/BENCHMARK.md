# Benchmark

How long PlumbStudio (version string 1.2.0, the code in this repository) takes for the things you do most, measured on one machine on
2026-12-13. These are real runs of [`scripts/benchmark.py`](../scripts/benchmark.py), not estimates;
the raw numbers are in [`benchmark/results.json`](benchmark/results.json).

| Operation | Median | 95th percentile | Runs |
|---|---|---|---|
| check one revision (2,000-character body) | 1.76 ms | 2.52 ms | 500 |
| generate 4 drafts from a brief (templates) | 2.12 ms | 2.76 ms | 500 |
| report, all 4 formats, 100 drafts (in memory) | 11.23 ms | 12.67 ms | 50 |
| `plumbstudio demo` end to end (new process) | 1377.91 ms | 1476.32 ms | 15 |
| MCP server: start, initialize, one check_copy (new process) | 1192.88 ms | 1370.26 ms | 15 |
| `plumbstudio --version` (new process: Python start-up floor) | 1225.18 ms | 1531.90 ms | 15 |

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

- OS: Windows 11 (10.0.26300)
- CPU: Intel64 Family 6 Model 186 Stepping 2, GenuineIntel (20 logical cores)
- Python: CPython 3.11.8
- Antivirus and other programs were running as usual; no tuning.

## Run it yourself

```sh
pip install -e .
python scripts/benchmark.py
```

It rewrites this page and `docs/benchmark/results.json` with your machine's numbers.
