# Catch an invented claim

A copywriter's revision adds "Trusted by 4,000 bookkeepers and 3x faster than spreadsheets".
Neither is in [`brief.json`](brief.json). PlumbStudio's `unsupported_claims` check flags both,
`plumbstudio report` exits 1 (so CI fails), and `approve` refuses the revision until a reviewer
fixes it or overrides on purpose with `--force`.

Run from the repository root (offline, no AI provider):

```sh
python examples/catch-an-invented-claim/run.py
```

It writes to `examples/catch-an-invented-claim/out/` (delete that folder to run it again), prints
the Markdown report with the failed check, and exits 0 when both the report and the approval
refused the claim. The same steps by hand:

```sh
plumbstudio --workspace out/workspace.json generate brief.json --channels Email
plumbstudio --workspace out/workspace.json revise <draft_id> --author Sam --body "... Trusted by 4,000 bookkeepers ..."
plumbstudio --workspace out/workspace.json report      # exit 1
plumbstudio --workspace out/workspace.json approve <draft_id> --reviewer Ada   # exit 1, refused
```

To make a true claim pass, add it to `product_facts` and generate new drafts.
