"""Tests for importer and generator modules."""

import json
import tempfile
import unittest
from pathlib import Path

from plumbstudio.importer import load_brief, load_brand_guidelines
from plumbstudio.generator import generate_drafts, DEFAULT_CHANNELS
from plumbstudio.models import BrandGuidelines, Brief


class TestImporter(unittest.TestCase):
    """Tests for loading briefs and brand guidelines."""

    def test_load_minimal_fixture(self):
        """Test loading the minimal demo fixture.json."""
        brief = load_brief("demo/fixture.json")

        self.assertEqual(brief.product, "Field Notes Kit")
        self.assertEqual(brief.benefit, "Capture site observations in one pocket notebook.")
        self.assertEqual(brief.cta, "Preview the field guide.")
        self.assertEqual(brief.audience, "Field teams")
        self.assertEqual(brief.product_facts, [])
        self.assertEqual(brief.audience_notes, "")
        self.assertIsNone(brief.brand)

    def test_load_brief_from_dict(self):
        """Test loading a brief from a dict."""
        data = {
            "product": "Test Product",
            "benefit": "Test benefit",
            "cta": "Buy now",
            "audience": "Test audience",
            "product_facts": ["Fact 1", "Fact 2"],
            "audience_notes": "Notes about audience",
        }
        brief = load_brief(data)

        self.assertEqual(brief.product, "Test Product")
        self.assertEqual(brief.product_facts, ["Fact 1", "Fact 2"])
        self.assertEqual(brief.audience_notes, "Notes about audience")

    def test_load_brief_missing_required_field_raises(self):
        """Test that missing required fields raise ValueError."""
        data = {
            "product": "Test Product",
            "benefit": "Test benefit",
            # missing cta and audience
        }
        with self.assertRaises(ValueError) as cm:
            load_brief(data)
        self.assertIn("cta", str(cm.exception))
        self.assertIn("audience", str(cm.exception))

    def test_load_brief_from_file_missing_field(self):
        """Test loading from file with missing required field."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump({"product": "Test", "benefit": "Benefit"}, f)
            temp_path = f.name

        try:
            with self.assertRaises(ValueError) as cm:
                load_brief(temp_path)
            self.assertIn("cta", str(cm.exception))
        finally:
            Path(temp_path).unlink()

    def test_load_brand_guidelines(self):
        """Test loading brand guidelines."""
        data = {
            "voice": "Professional and friendly",
            "editorial_guidelines": "Use Oxford comma",
            "banned_terms": ["spam", "guaranteed"],
            "channel_max_lengths": {"Email": 500, "Social": 280},
        }
        brand = load_brand_guidelines(data)

        self.assertEqual(brand.voice, "Professional and friendly")
        self.assertEqual(brand.banned_terms, ["spam", "guaranteed"])
        self.assertEqual(brand.channel_max_lengths["Email"], 500)

    def test_load_brand_from_file(self):
        """Test loading brand guidelines from file."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump({"voice": "Casual", "banned_terms": ["badword"]}, f)
            temp_path = f.name

        try:
            brand = load_brand_guidelines(temp_path)
            self.assertEqual(brand.voice, "Casual")
            self.assertEqual(brand.banned_terms, ["badword"])
        finally:
            Path(temp_path).unlink()

    def test_brief_with_brand(self):
        """Test brief with embedded brand guidelines."""
        data = {
            "product": "Test Product",
            "benefit": "Test benefit",
            "cta": "Buy now",
            "audience": "Test audience",
            "brand": {
                "voice": "Professional",
                "banned_terms": ["spam"],
            },
        }
        brief = load_brief(data)

        self.assertIsNotNone(brief.brand)
        self.assertEqual(brief.brand.voice, "Professional")
        self.assertEqual(brief.brand.banned_terms, ["spam"])


class TestGenerator(unittest.TestCase):
    """Tests for channel-specific draft generation."""

    def setUp(self):
        self.brief = Brief(
            product="Test Product",
            benefit="Test benefit for users.",
            cta="Sign up now",
            audience="Developers",
            product_facts=["Fact 1", "Fact 2"],
            audience_notes="They love coding",
        )

    def test_generate_default_channels(self):
        """Test generating drafts for default channels (Email, Social)."""
        drafts = generate_drafts(self.brief)

        self.assertEqual(len(drafts), 2)
        channels = {d.channel for d in drafts}
        self.assertEqual(channels, {"Email", "Social"})

        # Check Email draft
        email_draft = next(d for d in drafts if d.channel == "Email")
        self.assertEqual(email_draft.status, "awaiting_review")
        self.assertEqual(len(email_draft.revisions), 1)
        self.assertIn("Test Product", email_draft.latest_revision.body)
        self.assertIn("Test benefit", email_draft.latest_revision.body)
        self.assertIn("Sign up now", email_draft.latest_revision.body)
        self.assertIsNotNone(email_draft.latest_revision.subject)

        # Check Social draft
        social_draft = next(d for d in drafts if d.channel == "Social")
        self.assertEqual(social_draft.status, "awaiting_review")
        self.assertIn("Developers", social_draft.latest_revision.body)
        self.assertIn("Discover Test Product", social_draft.latest_revision.body)

    def test_generate_all_channels(self):
        """Test generating drafts for all supported channels."""
        drafts = generate_drafts(self.brief, channels=DEFAULT_CHANNELS)

        self.assertEqual(len(drafts), 4)
        channels = {d.channel for d in drafts}
        self.assertEqual(channels, set(DEFAULT_CHANNELS))

    def test_generate_specific_channels(self):
        """Test generating drafts for specific channels."""
        drafts = generate_drafts(self.brief, channels=["LinkedIn", "Blog"])

        self.assertEqual(len(drafts), 2)
        channels = {d.channel for d in drafts}
        self.assertEqual(channels, {"LinkedIn", "Blog"})

    def test_guideline_checks_attached(self):
        """Test that guideline checks are attached to initial revision."""
        drafts = generate_drafts(self.brief)

        for draft in drafts:
            revision = draft.latest_revision
            self.assertGreater(len(revision.checks), 0)

            # Check for expected check types
            check_rules = {c.rule for c in revision.checks}
            self.assertIn("banned_terms", check_rules)
            self.assertIn("max_length", check_rules)
            self.assertIn("required_cta", check_rules)
            self.assertIn("required_product", check_rules)

    def test_banned_terms_check_fails(self):
        """Test that banned terms check fails when term is present."""
        brand = BrandGuidelines(banned_terms=["spam", "guaranteed"])
        brief = Brief(
            product="Test Product",
            benefit="This is guaranteed spam free.",
            cta="Buy now",
            audience="Users",
            brand=brand,
        )

        drafts = generate_drafts(brief)
        for draft in drafts:
            banned_check = next(c for c in draft.latest_revision.checks if c.rule == "banned_terms")
            self.assertFalse(banned_check.passed)
            self.assertIn("guaranteed", banned_check.detail)
            self.assertIn("spam", banned_check.detail)

    def test_banned_terms_check_passes(self):
        """Test that banned terms check passes when no banned terms."""
        brand = BrandGuidelines(banned_terms=["spam", "guaranteed"])
        brief = Brief(
            product="Test Product",
            benefit="This is a clean benefit.",
            cta="Buy now",
            audience="Users",
            brand=brand,
        )

        drafts = generate_drafts(brief)
        for draft in drafts:
            banned_check = next(c for c in draft.latest_revision.checks if c.rule == "banned_terms")
            self.assertTrue(banned_check.passed)

    def test_max_length_check(self):
        """Test max length check for channels."""
        brand = BrandGuidelines(channel_max_lengths={"Social": 50})
        brief = Brief(
            product="Test Product",
            benefit="This is a very long benefit that exceeds the limit",
            cta="Buy now",
            audience="Users",
            brand=brand,
        )

        drafts = generate_drafts(brief, channels=["Social"])
        social_draft = drafts[0]
        length_check = next(c for c in social_draft.latest_revision.checks if c.rule == "max_length")
        self.assertFalse(length_check.passed)

    def test_required_cta_check(self):
        """Test required CTA mention check."""
        brief = Brief(
            product="Test Product",
            benefit="Test benefit",
            cta="Sign up now",
            audience="Users",
        )

        drafts = generate_drafts(brief)
        for draft in drafts:
            cta_check = next(c for c in draft.latest_revision.checks if c.rule == "required_cta")
            self.assertTrue(cta_check.passed)

    def test_required_product_check(self):
        """Test required product mention check."""
        brief = Brief(
            product="Test Product",
            benefit="Test benefit",
            cta="Buy now",
            audience="Users",
        )

        drafts = generate_drafts(brief)
        for draft in drafts:
            product_check = next(c for c in draft.latest_revision.checks if c.rule == "required_product")
            self.assertTrue(product_check.passed)

    def test_draft_has_correct_brief_id(self):
        """Test that drafts carry the correct brief_id."""
        brief = Brief(
            brief_id="test-brief-123",
            product="Test Product",
            benefit="Test benefit",
            cta="Buy now",
            audience="Users",
        )

        drafts = generate_drafts(brief)
        for draft in drafts:
            self.assertEqual(draft.brief_id, "test-brief-123")


if __name__ == "__main__":
    unittest.main()