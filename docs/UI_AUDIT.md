# PlumbStudio UI audit

An audit of the PlumbStudio desktop app before and after it moved to the shared Plumbnote
design system (`plumbnote-common` 0.2, see its `DESIGN.md` and `docs/ROLLOUT.md`). It follows
the PlumbCenter redesign. Startup time is in [PERFORMANCE_AUDIT.md](PERFORMANCE_AUDIT.md).

## Method

- The real app drew every screen; none are mock-ups. [`scripts/capture_screens.py`](../scripts/capture_screens.py)
  builds the main window against the demo workspace (`plumbstudio demo`). Everything goes in a
  temporary folder, so no real settings are used. Each page is saved with `QWidget.grab()`.
- It uses the real Windows platform plugin. The windows are flagged `WA_DontShowOnScreen`
  so nothing appears on the desktop. The `offscreen` plugin was tried first and dropped: it
  has no system fonts on Windows, so every letter came out as a box.
- What was captured:
  - every page (Brief & Brand, Drafts & Review, Schedule, Settings) in dark and light, at
    1280x800 and at 900x600 (the smallest useful size);
  - the guide (the `?` key);
  - the Drafts and Schedule pages of an empty workspace.
- The same script ran against the code before the change (`feat/plumbcheck-parity`,
  7c784f4) and after it. All 22 images of each side are in
  [`docs/design/before`](design/before) and [`docs/design/after`](design/after).
- Not audited:
  - native dialogs (file pickers, message boxes) and the command palette (Ctrl+K);
  - the AI-generation loading state, because that needs a configured provider, and none
    is used here.

## Findings before, and what changed

| # | Finding (before) | Severity | Change (after) |
|---|---|---|---|
| 1 | The accent is a saturated blue (`#2d6cdf`). It is unrelated to the app's lilac tile and to the other Plumb apps. It fills every default button, the selected sidebar item, the status bar pill, list selections and menu highlights, so the eye has nowhere to land. | High | Accent from the tile: `#d5a8f4` in dark (the tile colour itself) and `#8e30cf` in light (the same hue, deepened to pass WCAG AA on white). It is used only for the primary action of a page (Generate drafts, Approve, Schedule, the guide's Next), the current tab, focus and progress. Selection and the current page use a soft tint. |
| 2 | At 900x600 every page except Settings is wider than the window and scrolls sideways. Buttons are cut off ("Rer…" for Remove, the Schedule button, "Export Presets…"). At 1280x800 the Brief page also scrolls sideways. | High | Combo boxes size to a short minimum, not to their longest item. Below a page width of 820 px (1000 px for Drafts), side-by-side groups stack: the brief and brand columns, the channel and generation groups, the preset buttons, the draft queue / editor / review columns, and the schedule actions. No page scrolls sideways at 900x600 or 1280x800. |
| 3 | The font is whatever the system has (`"Segoe UI", sans-serif` in the stylesheet). The fallback list also costs startup time (see the performance audit). | Medium | Bundled Inter and JetBrains Mono (SIL OFL) from `plumbnote-common`, one family per rule. The command shown in the guide uses JetBrains Mono. |
| 4 | Sidebar icons are hand-drawn `QPainter` shapes at a 5 px stroke, and the selected one turns white on blue. | Medium | Lucide icons (ISC) at 16 px, stroke 1.75, tinted muted. The current page has a soft tint. `pen-line` and `calendar-check` are not in the shared set yet, so they ship in `plumbstudio/ui/lucide` until they move there. |
| 5 | Status shows as bold pills with hard-coded colours, set through inline style sheets (readiness, provider sync, the A/B winner, the status bar). | Medium | Shared soft badges (`badge` / `badgeTone`): success, warning or neutral. The status bar is plain muted text. There are no inline style sheets left in `plumbstudio/ui` (a test checks this). |
| 6 | Empty states: an empty workspace shows an empty list with a one-line muted note. Schedule shows an empty table with its headers. | Medium | The shared `EmptyState` (icon, title, one line of help): "No drafts yet", "No drafts match these filters", "Nothing scheduled yet", "Nothing on this day". On Drafts the two actions stay below it (Go to Brief & Brand is the primary). |
| 7 | Error states: a damaged `presets.json` shows only as a tooltip on the preset box, plus a status-bar message that disappears. | Medium | A warning `Banner` at the top of Brief & Brand, which stays until the file is readable again. |
| 8 | Loading: while an AI provider generates, the only sign is the button text "Generating…". | Low | The shared `Spinner` turns next to the button while it is generating. |
| 9 | Theme: Dark or Light only. The app always started with the dark stylesheet, even when Light was saved; only the status colours followed the saved theme. | Medium | Dark, Light or System. System follows the OS live (`colorSchemeChanged`) and is saved to the shared `settings.json` as `"system"`, as in PlumbCenter. The theme is applied once, before any widget exists. |
| 10 | Button labels are in Title Case ("Generate Drafts", "Bulk Approve", "Reload Providers"), unlike the other Plumb apps. | Low | Sentence case throughout ("Generate drafts", "Bulk approve", "Reload providers"). Page names (Brief & Brand, Drafts & Review) stay as they are. |
| 11 | The guide (from the parity PR) used an inline style for its step title. Its buttons all had the same weight, and the command line read "Command line: …". | Low | The step title uses the shared subhead role, and the text uses the body role. The command is in mono as `$ plumbstudio …`, with the step count muted. Next is the primary button, Close is a ghost button, and the tour list matches the sidebar width (208 px). |
| 12 | A full-width bordered "Toggle dark / light" button sits at the bottom of the sidebar. | Low | A quiet ghost button with a sun or moon icon. |

## Before / after

| | Before | After |
|---|---|---|
| Brief & Brand, light, 1280x800 | ![](design/before/brief-light-1280x800.png) | ![](design/after/brief-light-1280x800.png) |
| Brief & Brand, light, 900x600 | ![](design/before/brief-light-900x600.png) | ![](design/after/brief-light-900x600.png) |
| Drafts & Review, dark, 1280x800 | ![](design/before/drafts-dark-1280x800.png) | ![](design/after/drafts-dark-1280x800.png) |
| Drafts & Review, dark, 900x600 | ![](design/before/drafts-dark-900x600.png) | ![](design/after/drafts-dark-900x600.png) |
| Schedule, light, 900x600 | ![](design/before/schedule-light-900x600.png) | ![](design/after/schedule-light-900x600.png) |
| Settings, dark, 1280x800 | ![](design/before/settings-dark-1280x800.png) | ![](design/after/settings-dark-1280x800.png) |
| Empty workspace, Drafts | ![](design/before/empty-drafts-light.png) | ![](design/after/empty-drafts-light.png) |
| Empty workspace, Schedule | ![](design/before/empty-schedule-dark.png) | ![](design/after/empty-schedule-dark.png) |
| Guide (`?`) | ![](design/before/guide-dark.png) | ![](design/after/guide-dark.png) |

## Accent

The accent is set in one place, `ACCENT` in [`plumbstudio/ui/theme.py`](../plumbstudio/ui/theme.py),
and the founder can change it there. `tests/test_design_system.py` checks two things. First, the
dark value is the tile colour. Second, both values reach WCAG AA (4.5:1): for text on the
accent, and for accent-coloured text on the window and on surfaces.
`plumbnote-common` 0.2 lists a violet accent for PlumbStudio (`#c4b5fd` / `#6d28d9`). The
tile colour wins here. If the founder keeps it, `APP_ACCENTS["plumbstudio"]` in
`plumbnote-common` should change to match.

## Left as they were

- The menu bar and native dialogs follow the OS, as in PlumbCenter.
- Spin boxes keep Qt's small step arrows; typing and the mouse wheel work as before.
- The readiness labels ("Ready to Ship", "Needs Attention") come from the scorecard model,
  which the CLI and reports also use. They were not renamed.

## Reproduce

```powershell
python scripts\capture_screens.py . docs\design\after
```
