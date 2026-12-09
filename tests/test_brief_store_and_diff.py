"""Tests for brief persistence, revision diff, and schedule export."""

import csv
import json
import tempfile
import unittest
from pathlib import Path

from plumbstudio.brief_store import BriefStore
from plumbstudio.generator import generate_drafts, run_guideline_checks
from plumbstudio.models import BrandGuidelines, Brief
from plumbstudio.queue import EditorialQueue
from plumbstudio.scheduler import LocalSchedulingAdapter


class TestBriefStore(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.root = Path(self.temp_dir)
        self.store = BriefStore(self.root)

    def tearDown(self):
        import shutil

        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _brief(self, brief_id="brief-1"):
        return Brief(
            brief_id=brief_id,
            product="Field Notes Kit",
            benefit="Capture site observations in one pocket notebook.",
            cta="Preview the field guide.",
            audience="Field teams",
            product_facts=["Pocket sized"],
            audience_notes="Site technicians",
            editorial_guidelines="Stay practical",
            brand=BrandGuidelines(
                voice="Direct",
                banned_terms=["spam"],
                channel_max_lengths={"Email": 500, "Social": 280},
            ),
        )

    def test_save_and_load_roundtrip(self):
        brief = self._brief()
        brand = brief.brand
        self.store.save(brief=brief, brand=brand)

        self.assertTrue((self.root / ".plumbstudio" / "briefs.json").is_file())
        self.assertTrue((self.root / ".plumbstudio" / "brand.json").is_file())

        restored = BriefStore(self.root)
        loaded = restored.load()
        self.assertEqual(len(loaded["briefs"]), 1)
        self.assertEqual(loaded["briefs"][0].product, "Field Notes Kit")
        self.assertEqual(loaded["briefs"][0].brand.voice, "Direct")
        self.assertEqual(loaded["briefs"][0].product_facts, ["Pocket sized"])
        self.assertEqual(restored.load_brand().banned_terms, ["spam"])
        self.assertEqual(restored.load_brand().channel_max_lengths["Email"], 500)

    def test_upsert_brief_by_id(self):
        self.store.save_brief(self._brief("one"))
        second = self._brief("two")
        second.product = "Second Product"
        self.store.save_brief(second)
        updated = self._brief("one")
        updated.benefit = "Updated benefit"
        self.store.save_brief(updated)

        briefs = {item.brief_id: item for item in self.store.load_briefs()}
        self.assertEqual(set(briefs), {"one", "two"})
        self.assertEqual(briefs["one"].benefit, "Updated benefit")
        self.assertEqual(briefs["two"].product, "Second Product")

    def test_missing_store_is_empty(self):
        self.assertEqual(self.store.load_briefs(), [])
        self.assertIsNone(self.store.load_brand())
        self.assertIsNone(self.store.load_brief())

    def test_import_and_export_brief_and_brand(self):
        brief = self.store.import_brief(Path("demo") / "fixture.json")
        self.assertEqual(brief.product, "Field Notes Kit")
        self.assertEqual(self.store.load_brief(brief.brief_id).audience, "Field teams")

        exported = self.root / "exported-brief.json"
        self.store.export_brief(brief, exported)
        payload = json.loads(exported.read_text(encoding="utf-8"))
        self.assertEqual(payload["product"], "Field Notes Kit")
        self.assertEqual(payload["cta"], "Preview the field guide.")

        brand_file = self.root / "brand-in.json"
        brand_file.write_text(
            json.dumps({"voice": "Warm", "banned_terms": ["guarantee"]}),
            encoding="utf-8",
        )
        brand = self.store.import_brand(brand_file)
        self.assertEqual(brand.voice, "Warm")
        self.assertEqual(self.store.load_brand().banned_terms, ["guarantee"])

        brand_out = self.root / "brand-out.json"
        self.store.export_brand(brand, brand_out)
        self.assertEqual(json.loads(brand_out.read_text(encoding="utf-8"))["voice"], "Warm")

    def test_corrupt_briefs_file_raises(self):
        self.store.root.mkdir(parents=True)
        self.store.briefs_path.write_text("{", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.store.load_briefs()


class TestRevisionDiffAndScheduleExport(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.root = Path(self.temp_dir)
        self.queue = EditorialQueue(str(self.root / "workspace.json"))
        self.scheduler = LocalSchedulingAdapter(str(self.root / "schedules.json"))
        self.brief = Brief(
            brief_id="brief-1",
            product="Widget",
            benefit="Saves time",
            cta="Buy now",
            audience="Builders",
            brand=BrandGuidelines(banned_terms=["spam"]),
        )

    def tearDown(self):
        import shutil

        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_compute_diff_between_revisions(self):
        drafts = generate_drafts(self.brief, channels=["Email"])
        self.queue.enqueue(drafts)
        draft_id = drafts[0].draft_id
        original = drafts[0].latest_revision.body
        self.queue.revise(
            draft_id,
            "Updated Widget copy.\nBuy now",
            "copywriter",
            "Tightened",
            subject="New subject",
        )

        diff = self.queue.compute_diff(draft_id, 1, 2)
        self.assertIn("--- v1", diff)
        self.assertIn("+++ v2", diff)
        self.assertIn(f"-{original.splitlines()[0]}", diff)
        self.assertIn("+Updated Widget copy.", diff)
        self.assertIn("+Subject: New subject", diff)

    def test_compute_diff_missing_revision_raises(self):
        drafts = generate_drafts(self.brief, channels=["Email"])
        self.queue.enqueue(drafts)
        draft_id = drafts[0].draft_id
        with self.assertRaises(ValueError):
            self.queue.compute_diff(draft_id, 1, 9)
        with self.assertRaises(ValueError):
            self.queue.compute_diff("missing", 1, 2)

    def test_revise_reuses_public_guideline_checks(self):
        drafts = generate_drafts(self.brief, channels=["Email"])
        self.queue.enqueue(drafts)
        draft_id = drafts[0].draft_id
        revised = self.queue.revise(
            draft_id,
            "This is spam. Buy now",
            "copywriter",
            brief=self.brief,
        )
        checks = revised.latest_revision.checks
        banned = next(check for check in checks if check.rule == "banned_terms")
        self.assertFalse(banned.passed)
        direct = run_guideline_checks(self.brief, "Email", "This is spam. Buy now")
        self.assertFalse(next(check for check in direct if check.rule == "banned_terms").passed)

    def test_export_csv_and_json_delivery_history(self):
        drafts = generate_drafts(self.brief, channels=["Email"])
        self.queue.enqueue(drafts)
        draft = self.queue.approve(drafts[0].draft_id, "reviewer")
        schedule = self.scheduler.schedule(draft, "2099-12-01T10:00:00Z")
        self.scheduler.mark_delivered(schedule.schedule_id, drafts=self.queue.drafts, receipt="receipt-1")

        json_path = self.root / "history" / "schedules.json"
        csv_path = self.root / "history" / "schedules.csv"
        self.scheduler.export_json(json_path)
        self.scheduler.export_csv(csv_path)

        payload = json.loads(json_path.read_text(encoding="utf-8"))
        self.assertEqual(len(payload["schedules"]), 1)
        record = payload["schedules"][0]
        self.assertEqual(record["status"], "delivered")
        self.assertEqual(record["receipt"], "receipt-1")
        self.assertEqual(record["draft_id"], draft.draft_id)
        self.assertTrue(record["delivered_at"])

        with csv_path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(rows[0]["schedule_id"], schedule.schedule_id)
        self.assertEqual(rows[0]["status"], "delivered")
        self.assertEqual(rows[0]["channel"], "Email")
        self.assertEqual(rows[0]["receipt"], "receipt-1")
        self.assertTrue(rows[0]["delivered_at"])

    def test_export_empty_history(self):
        json_path = self.root / "empty.json"
        csv_path = self.root / "empty.csv"
        self.scheduler.export_json(json_path)
        self.scheduler.export_csv(csv_path)
        self.assertEqual(json.loads(json_path.read_text(encoding="utf-8"))["schedules"], [])
        self.assertTrue(csv_path.read_text(encoding="utf-8").startswith("schedule_id,"))


if __name__ == "__main__":
    unittest.main()
