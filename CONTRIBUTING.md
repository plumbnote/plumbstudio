# Contributing to PlumbStudio

Thank you for contributing to PlumbStudio!

## Development Setup

```sh
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -e ".[gui,dev]"
```

## Running Tests & Demo

All pull requests must keep the end-to-end demo, core unit/CLI tests, and headless Qt 6 GUI tests passing:

```sh
plumbstudio demo
QT_QPA_PLATFORM=offscreen python -m pytest -v
```

On Windows PowerShell:

```powershell
plumbstudio demo
$env:QT_QPA_PLATFORM = "offscreen"
python -m pytest -v
```

## Pull Request Workflow

1. Create a feature branch from `main` (e.g., `feat/my-improvement` or `fix/my-bugfix`). Never commit or push directly to `main`.
2. Keep changes focused, well-typed, and covered by automated tests.
3. Never commit API keys, local user paths, or `.plumbstudio/` workspace files.
4. Open a Pull Request against `main` and make sure GitHub Actions CI passes on Linux, Windows and macOS.

## Docs, website and examples

- User guides live in `docs/`; every command and flag in them must exist (run it before you write it).
- Build the docs website locally with `pip install markdown` and `python scripts/build_site.py dist/site`,
  then open `dist/site/index.html`. The Pages workflow publishes it from `main`.
- Each folder in `examples/` has a README with the exact command to run; `tests/test_examples.py`
  runs them all, so keep the commands in the README's first `sh` block.
- `python scripts/benchmark.py` re-measures and rewrites `docs/BENCHMARK.md`; never edit its numbers by hand.

Please follow the [code of conduct](CODE_OF_CONDUCT.md). Questions: [SUPPORT.md](SUPPORT.md).
