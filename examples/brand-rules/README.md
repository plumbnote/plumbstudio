# Brand rules: banned terms and length limits

Brand guidelines can live in their own file and apply to any brief. [`brand.json`](brand.json)
bans "revolutionary" and limits Social posts to 120 characters. The brief's own benefit says
"revolutionary", so every draft built from it fails `banned_terms`. (The Social template trims its
post to the channel limit, so it stays within 120 characters.) Fix the brief, not the draft: the
templates only reuse the brief's words.

Run from the repository root (offline, no AI provider):

```sh
plumbstudio --workspace examples/brand-rules/out/workspace.json generate examples/brand-rules/brief.json --brand examples/brand-rules/brand.json --channels Email Social
plumbstudio --workspace examples/brand-rules/out/workspace.json report
```

`generate` prints `Failed checks: banned_terms` under each draft; `report` lists the failures and
exits 1. Replace "revolutionary" in the brief with plain words, delete `out/`, and run both commands
again: the report exits 0.
