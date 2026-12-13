# PlumbStudio checks

Every revision of every draft, whoever wrote it, gets these checks. The same checks run in the
app (Guideline compliance), in `plumbstudio inspect` and `plumbstudio report`, and in the
`check_copy` MCP tool. A draft with a failed check cannot be approved unless the reviewer
overrides it on purpose (`approve --force`, recorded in the approval note).

| Rule | Fails when |
|---|---|
| `banned_terms` | The subject or body contains a term from the brand's `banned_terms` (also its plural and -ed/-ing forms). |
| `max_length` | Subject plus body is longer than the channel's limit: `channel_max_lengths`, else 280 for Social and 2000 for the others. |
| `required_cta` | The body does not contain the brief's `cta` word for word (case ignored). |
| `required_product` | The body does not name the brief's `product` (case ignored). |
| `required_audience` | Social only: the body does not name the brief's `audience`. |
| `unsupported_claims` | The copy states a figure with its unit ("20% faster", "10,000 crews"), a claim phrase (certified, award-winning, best-selling, guaranteed, "trusted by", named analysts and press...) or a quoted passage that the brief does not contain. |

`unsupported_claims` is a safety net for a reviewer, not a fact-checker: it cannot spot a claim
that is paraphrased or uses none of those words. To make a true claim pass, add it to the
brief's `product_facts` and generate new drafts.

## Exit codes

`plumbstudio report` exits 0 when every check on every draft's latest revision passed and 1 when
one failed, so a CI job can gate on it. 2 means bad input (flags, a damaged workspace), 3 an I/O or
internal error.
