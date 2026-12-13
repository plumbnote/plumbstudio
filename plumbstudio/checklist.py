"""Customizable pre-publish review checklist persistence."""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from ._io import write_json_atomic


@dataclass
class ChecklistItem:
    """A single pre-publish review checklist item."""

    label: str
    checked: bool = False
    required: bool = True
    item_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ChecklistItem":
        return cls(
            item_id=str(data.get("item_id") or str(uuid.uuid4())[:8]),
            label=str(data.get("label") or ""),
            checked=bool(data.get("checked", False)),
            required=bool(data.get("required", True)),
        )


def default_checklist_items() -> List[ChecklistItem]:
    return [
        ChecklistItem(item_id="chk-voice", label="Brand voice & tone verified", required=True),
        ChecklistItem(item_id="chk-links", label="Links & UTM parameters validated", required=True),
        ChecklistItem(item_id="chk-cta", label="CTA matches campaign brief", required=True),
        ChecklistItem(item_id="chk-legal", label="Claims & compliance sign-off", required=False),
    ]


class ReviewChecklistStore:
    """Local JSON-backed store for customizable pre-publish review checklists."""

    def __init__(self, workspace_dir: Optional[str | Path] = None) -> None:
        self.workspace_dir = Path(workspace_dir or ".plumbstudio")
        self.workspace_dir.mkdir(parents=True, exist_ok=True)
        self.checklist_path = self.workspace_dir / "checklist.json"
        self.items: List[ChecklistItem] = []
        self.load()

    def load(self) -> None:
        if not self.checklist_path.exists():
            self.items = default_checklist_items()
            return
        try:
            data = json.loads(self.checklist_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            # A damaged checklist must never stop the app from starting;
            # fall back to the defaults (the bad file is overwritten on save).
            self.items = default_checklist_items()
            return
        raw = data.get("items", []) if isinstance(data, dict) else data
        if not isinstance(raw, list):
            raw = []
        self.items = [ChecklistItem.from_dict(entry) for entry in raw if isinstance(entry, dict)]

    def save(self) -> None:
        write_json_atomic(self.checklist_path, {"items": [item.to_dict() for item in self.items]})

    def add_item(self, label: str, required: bool = True) -> ChecklistItem:
        cleaned = label.strip()
        if not cleaned:
            raise ValueError("Checklist item label cannot be empty")
        item = ChecklistItem(label=cleaned, checked=False, required=required)
        self.items.append(item)
        self.save()
        return item

    def toggle_item(self, item_id: str, checked: bool) -> bool:
        for item in self.items:
            if item.item_id == item_id:
                item.checked = bool(checked)
                self.save()
                return True
        return False

    def remove_item(self, item_id: str) -> bool:
        before = len(self.items)
        self.items = [i for i in self.items if i.item_id != item_id]
        if len(self.items) != before:
            self.save()
            return True
        return False

    def is_ready(self) -> bool:
        return all(item.checked for item in self.items if item.required)

    def completion_summary(self) -> str:
        req = [i for i in self.items if i.required]
        req_done = sum(1 for i in req if i.checked)
        total_done = sum(1 for i in self.items if i.checked)
        state = "Ready" if self.is_ready() else "Pending"
        # "key", not "required": the list is a reminder and does not block scheduling or posting.
        return f"Pre-publish checklist: {req_done}/{len(req)} key items ({total_done}/{len(self.items)} total) · {state}"
