# PlumbStudio

![PlumbStudio — Take one brief through review](assets/logo.png)

![content-operations](https://img.shields.io/badge/content--operations-D5A8F4?style=flat-square) ![marketing-automation](https://img.shields.io/badge/marketing--automation-D5A8F4?style=flat-square) ![editorial-workflow](https://img.shields.io/badge/editorial--workflow-D5A8F4?style=flat-square)

**A draft and approval workflow for marketing teams.** Turn a product brief into two channel-specific drafts. A local review queue shows a copywriter what to check before either draft can be scheduled.

## See it run

![Animated terminal output from the included PlumbStudio demo](assets/preview.gif)

From the repository root, run the preview with Python 3.8 or newer. It uses the standard library and a local fixture.

```sh
python demo/run.py
```

<details>
<summary>Read the demo output</summary>

```text
[Awaiting review] Email
Meet Field Notes Kit. Capture site observations in one pocket notebook. Preview the field guide.
[Awaiting review] Social
Field teams: Capture site observations in one pocket notebook. Discover Field Notes Kit.
```

</details>

## Explore the fixture

Read a product brief → Compose two channel drafts → Queue drafts for review.

Edit the audience or benefit and rerun the brief. The two templates use those fields differently. Both drafts stay local and carry an awaiting-review label.

[Edit the sample input](demo/fixture.json) · [Inspect the demo source](demo/run.py)

## Roadmap

The repository currently contains the standalone preview. Planned milestones follow in implementation order.

- [ ] **Brief and brand inputs** — Import product facts, audience notes and editorial guidelines.
- [ ] **Editorial workspace** — Track revisions and capture approval for each channel.
- [ ] **Scheduling adapters** — Schedule approved revisions and record delivery status.

Built by [Plumbnote](https://plumbnote.com).
