"""Regression guard: the ten integrated projects must remain discoverable.

Static source contract only, not a browser or deployment test. Uses synthetic demos.
"""
from pathlib import Path
import re
import unittest

# CI invokes this module explicitly; import the separate preview regression suite
# so its assertions actually run in the existing showcase CI step.
from test_showcase_preview_links import ShowcasePreviewTests  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {
    "01": ("Excel Rescue", "01-excel-rescue/demo.html"),
    "02": ("Sales Intelligence", "02-sales-intelligence/CASE_STUDY.md"),
    "03": ("API Bridge", "03-api-bridge/CASE_STUDY.md"),
    "04": ("CRM Lead Intelligence", "04-crm-lead-intelligence/README.md"),
    "05": ("Landing Page Studio", "05-landing-page-studio/index.html"),
    "06": ("Document Factory", "06-document-factory/README.md"),
    "07": ("Data Quality Auditor", "07-data-quality-auditor/README.md"),
    "08": ("Site Change Monitor", "08-site-change-monitor/README.md"),
    "09": ("Clinic Ops Report", "09-clinic-ops-report/README.md"),
    "10": ("RPA Invoice Reconciliation", "10-rpa-invoice-reconciliation/README.md"),
}


class MainShowcaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = (ROOT / "index.html").read_text(encoding="utf-8")
        cls.readme = (ROOT / "README.md").read_text(encoding="utf-8")

    def test_exactly_ten_numbered_cards_and_no_unapproved_projects(self):
        numbers = re.findall(r"<span>(0[1-9]|10) /", self.page)
        self.assertEqual(numbers, ["01", "05", "02", "03", "04", "06", "07", "08", "09", "10"])
        self.assertNotIn("Bug Fix Laboratory", self.page)
        self.assertNotIn("Business Operations API", self.page)

    def test_each_card_links_to_real_integrated_source(self):
        for number, (title, target) in EXPECTED.items():
            with self.subTest(project=number):
                cards = re.findall(r'<article class="card">.*?</article>', self.page, flags=re.DOTALL)
                matches = [card for card in cards if f"<span>{number} /" in card]
                self.assertEqual(len(matches), 1)
                self.assertIn(f"<h3>{title}</h3>", matches[0])
                self.assertIn(f'href="{target}"', matches[0])
                self.assertTrue((ROOT / target).is_file(), target)

    def test_prototype_labels_do_not_claim_production(self):
        for number in ("04", "05", "06", "07", "08"):
            card = next(card for card in re.findall(
                r'<article class="card">.*?</article>', self.page, flags=re.DOTALL
            ) if f"<span>{number} /" in card)
            self.assertIn("Prototype", card)
            self.assertNotIn("Production-ready", card)
        self.assertIn("not production-ready", self.page.lower())
        self.assertIn("human review", self.page.lower())

    def test_public_demo_routes_are_explicit_and_source_remains_available(self):
        base = "https://wellingtonmax.github.io/freelance-solutions-portfolio/"
        routes = {
            "01": "01-excel-rescue/try.html",
            "02": "02-sales-intelligence/sample-explorer.html",
            "03": "03-api-bridge/mapper.html",
            "04": "04-crm-lead-intelligence/demo-ui.html",
            "05": "05-landing-page-studio/index.html",
            "06": "06-document-factory/demo-ui.html",
            "07": "07-data-quality-auditor/demo-ui.html",
            "08": "08-site-change-monitor/demo-ui.html",
        }
        for number, target in routes.items():
            with self.subTest(project=number):
                self.assertIn(f"]({base}{target})", self.readme)
                self.assertIn(f"]({target})", self.readme)
                self.assertTrue((ROOT / target).is_file(), target)
        self.assertIn("Live on GitHub Pages", self.readme)
        self.assertNotIn("Publication not yet confirmed", self.readme)
        self.assertIn('href="01-excel-rescue/try.html"', self.page)

    def test_featured_project_cards_have_real_preview_assets_and_demo_links(self):
        featured = self.page.split('<div class="featured">', 1)[1].split("</section>", 1)[0]
        targets = {
            "excel-rescue": "01-excel-rescue/try.html",
            "landing-page-studio": "05-landing-page-studio/index.html",
            "sales-intelligence": "02-sales-intelligence/sample-explorer.html",
        }
        cards = re.findall(r'<article class="card">.*?</article>', featured, flags=re.DOTALL)
        self.assertEqual(len(cards), len(targets))
        for card, (slug, target) in zip(cards, targets.items()):
            with self.subTest(target=target):
                asset = f"assets/showcase/{slug}.webp"
                self.assertIn(f'src="{asset}"', card)
                self.assertIn('alt="', card)
                self.assertEqual((ROOT / asset).read_bytes()[8:12], b"WEBP")
                self.assertIn(f'class="btn demo" href="{target}"', card)
                self.assertTrue((ROOT / target).is_file())

    def test_readme_matches_integrated_tree(self):
        self.assertIn("## The ten core projects", self.readme)
        self.assertNotIn("Planned portfolio expansion", self.readme)
        for number, (_, target) in EXPECTED.items():
            with self.subTest(project=number):
                self.assertIn(f"| **{number} ·", self.readme)
                self.assertIn(f"]({target})", self.readme)
                self.assertTrue((ROOT / target).is_file())


if __name__ == "__main__":
    unittest.main()
