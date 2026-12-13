# First campaign: one brief, four channels, one report

The smallest real run: generate Email, Social, LinkedIn and Blog drafts from
[`brief.json`](brief.json) with the built-in templates (offline, no AI provider, no account), then
report every draft's checks.

Run from the repository root:

```sh
plumbstudio --workspace examples/first-campaign/out/workspace.json generate examples/first-campaign/brief.json --channels Email Social LinkedIn Blog
plumbstudio --workspace examples/first-campaign/out/workspace.json report --format all --out examples/first-campaign/out/report
```

What you get:

- `out/workspace.json`: four drafts, all `awaiting_review`. Open it in the app with
  `plumbstudio-gui --workspace examples/first-campaign/out/workspace.json`.
- `out/report/report.md`, `report.json`, `report.html` and `junit.xml`. The report exits 0: the
  templates only use the brief's own words, so every check passes.

Note the brief puts "certified guide" in `product_facts`. Without that line, any copy that says
"certified" would fail `unsupported_claims`. The repository's own CI runs this example through the
PlumbStudio GitHub Action (`.github/workflows/action.yml`).
