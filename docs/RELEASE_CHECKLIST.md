# PlumbStudio 1.0.0 Release Checklist

Use this checklist before tagging and publishing a PlumbStudio `v1.0.0` release.

## 1. Automated Verification
- [x] **Standalone demo preserved**: `python demo/run.py` exits `0` and matches the documented output in `README.md` (`git diff demo/` is empty).
- [x] **Full unit & CLI suite**: `python -m unittest discover -s tests -v` passes with zero failures.
- [x] **Headless Qt 6 GUI & packaging suite**: `QT_QPA_PLATFORM=offscreen python -m pytest -v` passes 100% (core, BriefStore, PlumbCenter providers, CLI, packaging artifacts, live provider sync, accessibility/High-DPI, and all 4 desktop views).
- [x] **GitHub Actions CI**: Both `ubuntu-latest` and `windows-latest` matrix jobs are green on `main`.

## 2. Native Desktop App & UX Quality
- [x] **Native Qt 6 (`PySide6-Essentials`)**: Zero webapps or localhost servers; native file dialogs (`QFileDialog`), Dark & Light QSS themes (`Ctrl+T`), and vector icons.
- [x] **All 4 views verified**:
  - Brief & Brand Workspace (`Ctrl+1`)
  - Multi-Channel Draft Composer & Editorial Queue (`Ctrl+2`)
  - Schedule & Delivery Board with Calendar & CSV/JSON Export (`Ctrl+3`)
  - Settings & Live PlumbCenter Providers (`Ctrl+4`)
- [x] **PlumbCenter provider contract**: Reads `~/.plumbnote/providers.json` with OS keyring / Windows DPAPI / environment variable secret resolution and automatic fallback to deterministic local templates when unconfigured or offline.
- [x] **High-DPI & accessibility**: `PassThrough` scale factor rounding policy, keyboard shortcuts, and accessible names/descriptions on primary controls.

## 3. Windows Packaging & Smoke Test
- [x] **PyInstaller one-dir build**: `.\packaging\build.ps1 -Clean` produces `dist\PlumbStudio\PlumbStudio.exe` with multi-size icon (`packaging/plumbstudio.ico`) and version resource (`packaging/version_info.txt`, `1.0.0.0`).
- [x] **Packaged executable smoke test**: `PlumbStudio.exe --smoke-test` initializes cleanly under `QT_QPA_PLATFORM=offscreen` and exits `0`.

## 4. Repository Hygiene & Legal
- [x] **Version alignment**: `pyproject.toml`, `plumbstudio/__init__.py`, `packaging/version_info.txt`, and `CHANGELOG.md` all report `1.0.0`.
- [x] **License**: MIT `LICENSE` present at repository root.
- [x] **Security & privacy scrub**: No hardcoded secrets, API keys, or local user paths committed in tracked files; `.plumbstudio/`, `build/`, `dist/`, and `__pycache__/` excluded in `.gitignore`.
- [x] **Branch & PR hygiene**: All release work merged to `main` via reviewed Pull Requests with green CI.
