# PlumbStudio startup performance audit

This file records PlumbStudio's startup time before and after the move to the shared Plumbnote design
system. The UI changes are in [UI_AUDIT.md](UI_AUDIT.md).

The measurements were taken on 2026-12-13 on one machine:

- Windows 11 (10.0.26300), 20 logical cores
- CPython 3.11.8, PySide6 6.12.0
- the real Windows platform plugin (not `offscreen`)

**Before** is `feat/plumbcheck-parity` at 7c784f4. **After** is this branch, with
`plumbnote-common` 0.2.0.

## How it was measured

[`scripts/measure_startup.py`](../scripts/measure_startup.py) is adapted from PlumbCenter's
harness. Each run starts a fresh `python` process, which calls
`plumbstudio.ui.app.main(["--workspace", <demo workspace>, "--smoke-test"])`.

The harness records three times:

- **Imports**: interpreter start plus all imports.
- **Window build**: `QApplication`, the theme, the fonts and the main window.
- **First paint**: from process start until `show()` has painted the first frame.

Everything the app touches is in a temporary folder: the demo workspace, `PLUMBNOTE_HOME` and
`QSettings`. The update check is off, and nothing goes over the network.

Before and after run in turns: A, B, A, B, and so on. This way a busy machine or a warm disk
cache affects both sides alike.

There were two rounds of 15 runs per side, and the second round started with the other side.
In each round, run 1 follows a deleted `__pycache__` and is reported on its own. The medians
below are of runs 2–15.

## Results

| Median (runs 2–15) | Before | After | Change |
|---|---:|---:|---:|
| **First paint**, round 1 (before ran first) | 3070 ms | 2663 ms | **−407 ms** |
| **First paint**, round 2 (after ran first) | 3060 ms | 2491 ms | **−569 ms** |
| Imports, rounds 1 / 2 | 1280 / 1298 ms | 1345 / 1398 ms | +65 / +100 ms |
| Window build, rounds 1 / 2 | 1345 / 1295 ms | 893 / 683 ms | −452 / −612 ms |
| Fastest first paint, rounds 1 / 2 | 2271 / 2430 ms | 2112 / 2333 ms | |
| First run after deleting `__pycache__`, rounds 1 / 2 | 3319 / 3049 ms | 2925 / 3079 ms | |

**After is no slower: about 0.4–0.6 s faster to the first painted window.** The machine is
noisy: single runs of the same build differ by up to a second, mostly in the window build.
Both rounds agree on the direction and the size of the change.

## Where the time went

The breakdown comes from manual timers around each step and from `cProfile` of the window
constructor.

| Cost | Before | After | Cause |
|---|---|---|---|
| Font resolution | 20–500 ms, on the first widget that measures text, and again later | Rarer: the window-build median fell from about 1.3 s to 0.7–0.9 s | Before, the stylesheet named `"Segoe UI", sans-serif`, and the application font was the system UI font. On some runs, the first widget to measure text stalled while Qt resolved the font against the installed ones. After, `load_fonts()` registers the bundled Inter before any widget exists. The stylesheet names that one family, and the application font is set to Inter too. Setting the application font was what made the window build reliably faster: with the stylesheet change alone, the Brief page still stalled on some runs, because a widget there resolved the system font. |
| Saved theme | applied 0 times (bug) | applied once | Before, the app always applied the dark stylesheet, and a saved Light theme was never applied at startup. After, the saved theme (dark, light or system) is applied once, before the window is built. It costs nothing extra, because the stylesheet is set before the widgets exist. |
| `plumbnote-common` import | 0 | about 60–100 ms | New: the design package, its Qt layer and its stylesheet builder. |
| SVG icons | 0 | about 10 ms | QtSvg loads on the first icon, which is a sidebar icon. Then about a dozen Lucide icons are drawn (sidebar, theme button, empty states, spinner), and cached by colour. |

## Not changed, and why

- **Pages are built at startup.** All four pages are still built before the window shows.
  Building them lazily would save a little more, but tests reach into every page. Measure
  that first.
- **The packaged exe was not rebuilt or measured here.** `packaging/build.ps1` now bundles
  `plumbnote_common`'s fonts and icons (`--collect-data plumbnote_common`). The exe should
  be measured the same way as PlumbCenter's (`EnumWindows` until the window is visible)
  before a release.
- **Set the application font in `plumbnote-common`.** Setting it to the bundled family is
  worth doing there, in `load_fonts()` or `apply_theme()`, so every Plumb app gets it. It is
  done in `plumbstudio/ui/app.py` (`start_theme`) for now.

## Reproduce

```powershell
git worktree add ..\plumbstudio-before 7c784f4
python scripts\measure_startup.py ..\plumbstudio-before 15 .
python scripts\measure_startup.py . 15 ..\plumbstudio-before
```
