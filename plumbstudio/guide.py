"""Guided tours of PlumbStudio's main screens: one source for `plumbstudio guide`, the `?` key in
the app and the MCP resource plumbstudio://docs/guide."""

from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass(frozen=True)
class Step:
    title: str
    text: str
    cli: str = ""  # the same step from the command line, when there is one


@dataclass(frozen=True)
class Tour:
    key: str
    title: str
    page: int  # the app page the tour shows: 0 Brief & Brand, 1 Drafts & Review, 2 Schedule, 3 Settings
    steps: Tuple[Step, ...]


TOURS: Tuple[Tour, ...] = (
    Tour("brief", "Brief & Brand (Ctrl+1)", 0, (
        Step("Create your brand",
             "Press Create your brand (or New brand in the sidebar): company name, website, products, tone, "
             "editorial guidelines, banned terms and default channels. Briefs and drafts belong to the brand "
             "selected in the sidebar, and each brand sees only its own drafts and schedule."),
        Step("Start from something",
             "Under Quick start, pick a starter template and press Load Template, or press Load Sample "
             "Workspace to open a finished sample campaign in a separate Demo brand. File > Clear demo data "
             "removes it again.",
             "plumbstudio demo --out my-demo"),
        Step("Write the product brief",
             "Fill Product brief: product, benefit, call to action and audience are required. Put every "
             "fact the copy may state under product facts, one per line: the claim check only accepts "
             "figures and claims that appear in the brief.",
             "copy plumbstudio/demo_brief.json to brief.json and edit it"),
        Step("Set the brand rules",
             "Under Brand voice & guidelines, set the voice, banned terms and a length limit per channel. "
             "Save JSON… writes the brief to a file; Save Preset keeps the brand settings for later briefs."),
        Step("Generate drafts",
             "Tick the channels you want and press Generate Drafts. Without Use AI generation the built-in "
             "templates write the drafts offline; with it, the app asks before anything is sent.",
             "plumbstudio generate brief.json --channels Email Social LinkedIn Blog"),
    )),
    Tour("review", "Drafts & Review (Ctrl+2)", 1, (
        Step("Pick a draft",
             "The queue on the left lists every draft with its channel and status. New drafts are "
             "awaiting review.",
             "plumbstudio queue"),
        Step("Read the checks",
             "Guideline compliance shows each check: unsupported claims, banned terms, length, CTA and "
             "product mentions. A failed check blocks approval unless you override it on purpose.",
             "plumbstudio inspect <draft_id>"),
        Step("Edit and compare",
             "Press Edit, change the copy and press Save Revision. Revision diff shows what changed; "
             "Channels side by side compares the channels; A/B Variants scores two versions.",
             'plumbstudio revise <draft_id> --body "New copy" --author "Sam"'),
        Step("Approve or request changes",
             "Type your name, then Approve or Request Changes with a note. Bulk Approve acts on every "
             "selected draft whose checks pass. Ctrl+Z undoes any of it.",
             "plumbstudio approve <draft_id> --reviewer Ada"),
    )),
    Tour("schedule", "Schedule (Ctrl+3)", 2, (
        Step("Schedule approved copy",
             "Under Schedule an approved draft, pick the draft and a time, then press Schedule. Only "
             "approved revisions can be scheduled; editing one cancels its schedule.",
             "plumbstudio schedule <draft_id> --at 2027-06-01T10:00:00Z"),
        Step("Run the pre-publish checklist",
             "Tick the checklist items before you post. They are saved in checklist.json next to the "
             "workspace."),
        Step("Post it yourself, then record it",
             "PlumbStudio does not publish. Post the copy in your own tools, then press Mark Posted (or "
             "Mark Due as Posted) so the plan stays accurate.",
             "plumbstudio mark-posted --all-due"),
        Step("Export the plan",
             "Export .ics… for a calendar, Export CSV… or Export JSON… for a spreadsheet or script. The "
             "File menu exports the copy as Markdown or HTML.",
             "plumbstudio export plan.ics"),
    )),
    Tour("settings", "Settings (Ctrl+4)", 3, (
        Step("AI providers",
             "PlumbStudio reads the providers PlumbCenter manages in ~/.plumbnote/providers.json. Press "
             "Reload Providers after changing them there.",
             "plumbstudio ai-status"),
        Step("Appearance",
             "Choose dark or light (Ctrl+T toggles it); the choice is shared with PlumbCenter."),
        Step("Updates",
             "Help > Check for updates on startup turns the release check on or off. Set "
             "PLUMBSTUDIO_NO_UPDATE_CHECK=1 to turn it off everywhere.",
             "plumbstudio update-check"),
        Step("Reports and back-ups",
             "Ctrl+Shift+B backs the workspace up to a checksummed .zip; Ctrl+Shift+R restores one.",
             "plumbstudio report --format html --out report.html"),
    )),
)


def find(key: str) -> Optional[Tour]:
    return next((tour for tour in TOURS if tour.key == key), None)


def render(tours: Tuple[Tour, ...] = TOURS) -> str:
    """The tours as Markdown, for the terminal and the MCP resource."""
    lines = ["# PlumbStudio guide", "",
             "Press ? in the app to open these tours; each one shows the screen it describes.", ""]
    for tour in tours:
        lines += [f"## {tour.title}", ""]
        for number, step in enumerate(tour.steps, 1):
            lines.append(f"{number}. **{step.title}.** {step.text}")
            if step.cli:
                lines.append(f"   From the command line: `{step.cli}`")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
