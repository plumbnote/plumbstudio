# Contributing to PlumbStudio

Thank you for contributing to PlumbStudio!

## Development Setup

```sh
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -e ".[gui]" pytest
```

## Running Tests & Demo

All pull requests must keep the standalone demo, core unit/CLI tests, and headless Qt 6 GUI tests passing:

```sh
python demo/run.py
QT_QPA_PLATFORM=offscreen python -m pytest -v
```

On Windows PowerShell:

```powershell
python demo/run.py
$env:QT_QPA_PLATFORM = "offscreen"
python -m pytest -v
```

## Pull Request Workflow

1. Create a feature branch from `main` (e.g., `feat/my-improvement` or `fix/my-bugfix`). Never commit or push directly to `main`.
2. Keep changes focused, well-typed, and covered by automated tests.
3. Never commit API keys, local user paths, or `.plumbstudio/` workspace files.
4. Open a Pull Request against `main` and ensure GitHub Actions CI passes on both `ubuntu-latest` and `windows-latest`.
