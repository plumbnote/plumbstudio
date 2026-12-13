# Briefs and drafts

A brief describes one product for one campaign. PlumbStudio turns it into drafts for Email, Social, LinkedIn and Blog, then checks every revision of every draft against it.

## Writing a brief

A brief is a JSON file. The full schema is [plumbstudio/reference/brief.schema.json](../plumbstudio/reference/brief.schema.json). Unknown fields are refused.

| Field | Required | What it is |
|---|---|---|
| `product` | Yes | The product name. Every draft must mention it. |
| `benefit` | Yes | The main benefit, in one sentence. |
| `cta` | Yes | The call to action, for example `Book a morning tour.` Every draft must contain it word for word. |
| `audience` | Yes | Who it is for. Social drafts must mention it. |
| `product_facts` | No | A list of facts the copy may state. Put every figure and claim here. |
| `audience_notes` | No | More about the audience. |
| `editorial_guidelines` | No | How to write for this campaign. |
| `brief_id` | No | An id. A random one is made when it is missing. |
| `brand` | No | Brand guidelines (see below), or `null`. |

Example ([examples/first-campaign/brief.json](../examples/first-campaign/brief.json)):

```json
{
  "product": "Tidewater Kayak Tours",
  "benefit": "See the harbour seals from the water on a guided two-hour paddle.",
  "cta": "Book a morning tour.",
  "audience": "Visitors to the coast",
  "product_facts": [
    "Tours leave at 8:00 and 10:30 from the north pier",
    "Every boat has a certified guide",
    "No paddling experience needed"
  ],
  "audience_notes": "Families and first-time paddlers on a short trip.",
  "brand": {
    "voice": "Warm and plain",
    "editorial_guidelines": "Lead with what they will see.",
    "banned_terms": ["epic", "unforgettable"],
    "channel_max_lengths": {"Email": 1500, "Social": 280, "LinkedIn": 1000, "Blog": 3000}
  }
}
```

A figure or claim phrase in the copy that is not in the brief fails the `unsupported_claims` check. If a claim is true, add it to `product_facts`.

## Brand guidelines

Brand guidelines can sit in the brief's `brand` object, or in a separate file passed with `--brand`. The schema is [plumbstudio/reference/brand.schema.json](../plumbstudio/reference/brand.schema.json). Unknown fields are refused.

| Field | What it is |
|---|---|
| `voice` | The brand voice, for example `Practical and direct`. |
| `editorial_guidelines` | Writing rules. |
| `banned_terms` | Words that fail the `banned_terms` check. Plural and -ed/-ing forms count too. |
| `channel_max_lengths` | Character limit per channel (subject plus body). Defaults: Social 280, every other channel 2000. |

```sh
plumbstudio generate brief.json --brand brand.json
```

A `--brand` file replaces the brief's `brand` object. [examples/brand-rules/](../examples/brand-rules/) has a brief and brand file where the drafts fail `banned_terms` on purpose.

## Channels

The channels are `Email`, `Social`, `LinkedIn` and `Blog`. `generate` makes Email and Social unless you pass `--channels`:

```sh
plumbstudio generate brief.json --channels Email Social LinkedIn Blog
```

Email and Blog drafts have a subject line. Social drafts must name the audience.

## Templates or AI

**Templates (default).** The built-in templates only arrange the words in your brief. They add no adjectives, figures or claims. They run offline. The CLI and the MCP server always use templates.

**AI (app only, optional).** In the app, tick **Use AI generation** on the Brief & Brand page. PlumbStudio reads the provider setup from `~/.plumbnote/providers.json`, which [PlumbCenter](https://github.com/plumbnote/plumbcenter) manages. Supported providers: OpenAI, Anthropic, Gemini, OpenRouter, Groq, Z.ai, Ollama and Kilo.

Before the first request to a provider in a session, the app asks for consent. The dialog names the host and lists what is sent: the product brief, product facts, audience notes, brand voice, editorial guidelines and banned terms. Nothing else is sent. Choose No to stay offline.

AI drafts go through the same checks as any other revision. If AI is not ready, or a request fails, that channel uses the template and the app says why. Check the setup without sending anything:

```sh
plumbstudio ai-status
```

See [Troubleshooting](TROUBLESHOOTING.md#ai-status-says-not-ready).

## Checks

Every revision of every draft gets these checks, whoever wrote it:

- `banned_terms`
- `max_length`
- `required_cta`
- `required_product`
- `required_audience` (Social only)
- `unsupported_claims`

What each one does, and when it fails, is in [plumbstudio/reference/checks.md](../plumbstudio/reference/checks.md). The same checks run in the app, in `plumbstudio inspect`, in `plumbstudio report` and in the `check_copy` MCP tool.

`unsupported_claims` is a safety net for a reviewer, not a fact-checker. It cannot spot a claim that is paraphrased or uses none of the words it looks for.

A draft with a failed check cannot be approved unless the reviewer overrides it on purpose. See [Review and schedule](REVIEW_AND_SCHEDULE.md).
