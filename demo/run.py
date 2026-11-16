"""Make reviewable channel drafts from a fictional product brief."""
import json
from pathlib import Path

brief = json.loads(Path(__file__).with_name("fixture.json").read_text())
drafts = {
    "Email": f"Meet {brief['product']}. {brief['benefit']} {brief['cta']}",
    "Social": f"{brief['audience']}: {brief['benefit']} Discover {brief['product']}.",
}
for channel, copy in drafts.items():
    print(f"[Awaiting review] {channel}")
    print(copy)
