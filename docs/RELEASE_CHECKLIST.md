# PlumbStudio Release Checklist

Run through this before pushing a `vX.Y.Z` tag. The release workflow repeats the automated parts and refuses to publish if any fail.

## 1. Version and notes
- [ ] `plumbstudio/__init__.py` `__version__`, `pyproject.toml`, `packaging/version_info.txt`, `install.ps1`, `install.sh` and a `## [X.Y.Z]` heading in `CHANGELOG.md` all name the new version (`tests/test_packaging.py` enforces this), and so do `server.json` (both `version` fields), `plugins/plumbstudio/plugin.json` and `.claude-plugin/marketplace.json` (`tests/test_parity.py`).
- [ ] The `CHANGELOG.md` entry has Added / Fixed / Changed sections written for users.
- [ ] README screenshots are current: `python scripts/capture_screenshots.py`.

## 2. Automated checks (local)
- [ ] `plumbstudio demo` (installed from the release wheel) runs the whole campaign and ends with "nothing published".
- [ ] `QT_QPA_PLATFORM=offscreen python -m pytest` passes.
- [ ] `.\packaging\build.ps1 -Clean` builds `dist\PlumbStudio\PlumbStudio.exe` and its smoke tests pass (GUI start, `PlumbStudio.exe mcp` handshake, `skill path`) (run it from `pwsh`, or from Windows PowerShell without `2>&1`).
- [ ] `python -m build && python -m twine check --strict dist/*` passes.

## 3. Continuous integration
- [ ] CI is green on `main`: tests on Ubuntu (Python 3.11 and 3.13), Windows (3.11) and macOS (3.12), the Windows exe and MSIX build, plus `install.sh` install / reinstall / uninstall / tampered-download checks on Ubuntu and macOS.

## 4. Tag and publish
- [ ] `git tag vX.Y.Z && git push origin vX.Y.Z`
- [ ] The **Release** workflow builds the Windows zip, wheel and sdist, writes `SHA256SUMS.txt`, runs `install.ps1` (Windows) and `install.sh` (Ubuntu, macOS) against those exact files, then publishes the GitHub Release.
- [ ] On a clean machine, the one-line commands from the README install the new version, and `plumbstudio --version` prints it.

## 5. PyPI and Microsoft Store
- [ ] After the **Release** workflow succeeds for the tag, **Publish to PyPI** (`publish.yml`) re-runs the tests on the tagged commit and uploads with trusted publishing (one-time setup on pypi.org: publisher `plumbnote/plumbstudio`, workflow `publish.yml`, environment `pypi`).
- [ ] After the PyPI upload, the same workflow's **Publish to the MCP Registry** job runs `mcp-publisher` with GitHub OIDC (no token) and lists `server.json` as `io.github.plumbnote/plumbstudio`. The registry accepts it only if the PyPI README contains `mcp-name: io.github.plumbnote/plumbstudio` (it is at the top of `README.md`).
- [ ] Download the `plumbstudio-msix` artifact from the Release run and submit it in Partner Center ([MICROSOFT_STORE.md](MICROSOFT_STORE.md)).

## 6. Repository hygiene
- [ ] No secrets, API keys or personal paths in tracked files. `.plumbstudio/`, `build/`, `dist/` and caches are ignored.
- [ ] `LICENSE`, `SECURITY.md` and `CONTRIBUTING.md` are present and current.
