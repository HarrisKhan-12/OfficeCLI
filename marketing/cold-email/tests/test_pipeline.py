"""Tests for the cold-email pipeline.

    cd marketing/cold-email && python3 -m unittest discover -s tests -v

Stdlib only, no fixtures on disk beyond the shipped example data.
"""

from __future__ import annotations

import contextlib
import email
import io
import json
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline import assets, cli, compliance, model, outputs, render  # noqa: E402

CAMPAIGNS = ROOT / "campaigns"
PROSPECTS = ROOT / "data" / "prospects.example.csv"
SUPPRESSION = ROOT / "data" / "suppression.example.csv"


def make_prospect(**overrides) -> model.Prospect:
    row = {
        "email": "dev@example.com",
        "first_name": "Alex",
        "last_name": "Kim",
        "company": "Example Co",
        "domain": "",
        "country": "US",
        "campaign": "ai-devtools",
        "signal_reference": "your changelog",
        "signal_quote": "we gave up on pptx",
        "signal_url": "https://example.com/x",
        "current_stack": "python-pptx",
        "use_case": "export",
        "consent_basis": "",
        "notes": "",
    }
    row.update(overrides)
    return model.Prospect(row=row, row_number=1, source_path=Path("test.csv"))


def write_campaign(directory: Path, body: str, name: str = "t.toml") -> Path:
    path = directory / name
    path.write_text(textwrap.dedent(body), encoding="utf-8")
    return path


MINIMAL = """
    schema = 1
    id = "t"
    name = "Test"
    segment = "Test segment"
    required_fields = ["first_name"]

    [sender]
    name = "Robin Ellis"
    email = "robin@send.example.com"
    reply_to = "robin@send.example.com"
    company_legal_name = "Example Ltd"
    postal_address = "1 Example Way, City, ST 00000"
    unsubscribe_line = "Reply 'no' to stop."

    [asset]
    kind = "none"
    template = "one_pager"
    filename = ""

    [[touch]]
    id = "t1"
    day = 0
    subject = "hello {{first_name}}"
    body = "Hi {{first_name}}."
"""


class TestCampaignLoading(unittest.TestCase):
    def test_shipped_campaigns_all_load_and_lint_clean(self):
        campaigns = model.load_campaigns(CAMPAIGNS)
        self.assertEqual(len(campaigns), 4)
        for campaign in campaigns.values():
            self.assertEqual([], render.lint_campaign(campaign), campaign.id)

    def test_rejects_wrong_schema_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_campaign(Path(tmp), MINIMAL.replace("schema = 1", "schema = 99"))
            with self.assertRaisesRegex(model.ConfigError, "schema"):
                model.load_campaign(path)

    def test_rejects_missing_postal_address(self):
        """CAN-SPAM load-bearing: a campaign without one must not load."""
        with tempfile.TemporaryDirectory() as tmp:
            body = MINIMAL.replace('postal_address = "1 Example Way, City, ST 00000"', "")
            path = write_campaign(Path(tmp), body)
            with self.assertRaisesRegex(model.ConfigError, "postal_address"):
                model.load_campaign(path)

    def test_rejects_template_kind_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            body = MINIMAL.replace(
                'kind = "none"\n    template = "one_pager"\n    filename = ""',
                'kind = "pptx"\n    template = "one_pager"\n    filename = "x.pptx"',
            )
            path = write_campaign(Path(tmp), body)
            with self.assertRaisesRegex(model.ConfigError, "emits docx"):
                model.load_campaign(path)

    def test_rejects_duplicate_touch_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            body = MINIMAL + '\n    [[touch]]\n    id = "t1"\n    day = 3\n    subject = "s"\n    body = "b"\n'
            path = write_campaign(Path(tmp), body)
            with self.assertRaisesRegex(model.ConfigError, "duplicate touch id"):
                model.load_campaign(path)

    def test_touches_are_sorted_by_day(self):
        campaigns = model.load_campaigns(CAMPAIGNS)
        for campaign in campaigns.values():
            days = [t.day for t in campaign.touches]
            self.assertEqual(days, sorted(days), campaign.id)


class TestCompliance(unittest.TestCase):
    def setUp(self):
        self.campaigns = model.load_campaigns(CAMPAIGNS)
        self.campaign = self.campaigns["ai-devtools"]
        self.suppression = model.load_suppression(SUPPRESSION)

    def evaluate(self, prospect, **kwargs):
        return compliance.evaluate(prospect, self.campaign, self.suppression, **kwargs)

    def test_clean_us_row_is_sendable(self):
        self.assertTrue(self.evaluate(make_prospect()).sendable)

    def test_suppressed_email_is_blocked(self):
        decision = self.evaluate(make_prospect(email="derek@optedout.example.com"))
        self.assertEqual((compliance.BLOCK, "suppressed"), (decision.status, decision.code))

    def test_suppressed_domain_is_blocked(self):
        decision = self.evaluate(make_prospect(email="anyone@blockeddomain.example.com"))
        self.assertEqual(compliance.BLOCK, decision.status)

    def test_role_account_blocked_by_default_and_overridable(self):
        prospect = make_prospect(email="sales@example.com")
        self.assertEqual("role_account", self.evaluate(prospect).code)
        self.assertTrue(self.evaluate(prospect, allow_role_accounts=True).sendable)

    def test_invalid_email_is_blocked(self):
        self.assertEqual("invalid_email", self.evaluate(make_prospect(email="not-an-email")).code)

    def test_casl_country_requires_consent(self):
        decision = self.evaluate(make_prospect(country="CA"))
        self.assertEqual((compliance.HOLD, "consent_basis_missing"), (decision.status, decision.code))

    def test_casl_rejects_legitimate_interest(self):
        """CASL has no legitimate-interest basis — accepting it would be wrong."""
        decision = self.evaluate(make_prospect(country="CA", consent_basis="legitimate_interest"))
        self.assertEqual((compliance.HOLD, "basis_insufficient"), (decision.status, decision.code))

    def test_casl_accepts_implied_consent(self):
        self.assertTrue(self.evaluate(make_prospect(country="CA", consent_basis="implied_consent")).sendable)

    def test_gdpr_country_requires_documented_basis(self):
        decision = self.evaluate(make_prospect(country="DE"))
        self.assertEqual("documented_basis_missing", decision.code)

    def test_gdpr_accepts_legitimate_interest(self):
        self.assertTrue(self.evaluate(make_prospect(country="DE", consent_basis="legitimate_interest")).sendable)

    def test_uk_is_treated_as_gdpr(self):
        self.assertEqual("documented_basis_missing", self.evaluate(make_prospect(country="GB")).code)

    def test_unrecognised_basis_is_held(self):
        decision = self.evaluate(make_prospect(country="DE", consent_basis="vibes"))
        self.assertEqual("basis_unrecognised", decision.code)

    def test_missing_country_is_held(self):
        self.assertEqual("unknown_country", self.evaluate(make_prospect(country="")).code)

    def test_thin_personalization_goes_to_research(self):
        decision = self.evaluate(make_prospect(signal_quote=""))
        self.assertEqual((compliance.RESEARCH, "insufficient_personalization"),
                         (decision.status, decision.code))

    def test_blocks_outrank_research(self):
        """A suppressed row reports suppression, not its thin personalization."""
        decision = self.evaluate(make_prospect(email="derek@optedout.example.com", signal_quote=""))
        self.assertEqual("suppressed", decision.code)

    def test_footer_carries_address_and_optout(self):
        footer = compliance.footer_for(self.campaign)
        self.assertIn(self.campaign.sender.postal_address, footer)
        self.assertIn(self.campaign.sender.unsubscribe_line, footer)


class TestRendering(unittest.TestCase):
    def setUp(self):
        self.campaigns = model.load_campaigns(CAMPAIGNS)
        self.campaign = self.campaigns["ai-devtools"]

    def test_blank_field_raises_rather_than_substituting_nothing(self):
        context = render.build_context(make_prospect(first_name=""), self.campaign)
        with self.assertRaises(render.RenderError) as caught:
            render.render("Hi {{first_name}}.", context, where="test")
        self.assertEqual(["first_name"], caught.exception.missing)

    def test_missing_field_raises(self):
        context = render.build_context(make_prospect(), self.campaign)
        with self.assertRaises(render.RenderError):
            render.render("{{their_dog}}", context, where="test")

    def test_referenced_fields_are_deduped_in_order(self):
        self.assertEqual(["a", "b"], render.referenced_fields("{{a}} {{b}} {{a}}"))

    def test_reflow_rewraps_prose(self):
        text = "one two\nthree four"
        self.assertEqual("one two three four", render.reflow(text, width=40))

    def test_reflow_preserves_indented_blocks(self):
        block = "intro\n\n  officecli create f.docx\n  officecli close f.docx\n\nafter"
        out = render.reflow(block, width=40)
        self.assertIn("  officecli create f.docx\n  officecli close f.docx", out)

    def test_rendered_touch_appends_footer(self):
        rendered = render.render_touch(
            make_prospect(), self.campaign, self.campaign.touches[0],
            footer=compliance.footer_for(self.campaign),
            asset_filename="x.pptx", asset_command_count=11,
        )
        self.assertIn(self.campaign.sender.postal_address, rendered.body)
        self.assertTrue(rendered.body.rstrip().endswith(
            self.campaign.sender.postal_address.split(",")[-1].strip()))

    def test_no_unsubstituted_markers_survive(self):
        rendered = render.render_touch(
            make_prospect(), self.campaign, self.campaign.touches[0],
            footer=compliance.footer_for(self.campaign),
            asset_filename="x.pptx", asset_command_count=11,
        )
        self.assertNotIn("{{", rendered.body)
        self.assertNotIn("{{", rendered.subject)

    def test_lint_flags_field_not_guaranteed_by_required_fields(self):
        import dataclasses
        broken = dataclasses.replace(
            self.campaign,
            touches=(model.Touch("x", 0, "s", "body {{their_dog}}"),),
        )
        problems = render.lint_campaign(broken)
        self.assertTrue(any("their_dog" in p for p in problems), problems)

    def test_lint_flags_overlong_subject(self):
        import dataclasses
        broken = dataclasses.replace(
            self.campaign,
            touches=(model.Touch("x", 0, "s" * 80, "body {{first_name}}"),),
        )
        self.assertTrue(any("truncate" in p for p in render.lint_campaign(broken)))


class TestAssets(unittest.TestCase):
    def setUp(self):
        self.campaigns = model.load_campaigns(CAMPAIGNS)

    def test_one_pager_plans_a_docx(self):
        plan = assets.plan_for(make_prospect(), self.campaigns["oss-maintainers"])
        self.assertEqual("docx", plan.kind)
        self.assertGreater(plan.command_count, len(plan.batch))

    def test_mini_deck_plans_a_pptx(self):
        plan = assets.plan_for(make_prospect(), self.campaigns["ai-devtools"])
        self.assertEqual("pptx", plan.kind)
        self.assertTrue(any(op["type"] == "slide" for op in plan.batch))

    def test_plan_embeds_the_prospects_own_quote(self):
        plan = assets.plan_for(make_prospect(signal_quote="charts vanish on re-save"),
                               self.campaigns["oss-maintainers"])
        blob = json.dumps(plan.batch)
        self.assertIn("charts vanish on re-save", blob)

    def test_batch_ops_are_shaped_for_officecli_batch(self):
        plan = assets.plan_for(make_prospect(), self.campaigns["oss-maintainers"])
        for op in plan.batch:
            self.assertIn(op["command"], {"add", "set"})
            self.assertIn("props", op)
            if op["command"] == "add":
                self.assertIn("parent", op)
                self.assertIn("type", op)
            else:
                self.assertIn("path", op)

    def test_build_without_binary_still_writes_plan_and_script(self):
        plan = assets.plan_for(make_prospect(), self.campaigns["oss-maintainers"])
        with tempfile.TemporaryDirectory() as tmp:
            result = assets.build(plan, "brief.docx", Path(tmp), run_binary=False)
            self.assertEqual(assets.PLANNED, result.status)
            self.assertTrue(result.plan_path.exists())
            self.assertTrue(result.script_path.exists())
            self.assertEqual(plan.batch, json.loads(result.plan_path.read_text()))

    def test_build_script_is_relocatable(self):
        plan = assets.plan_for(make_prospect(), self.campaigns["oss-maintainers"])
        with tempfile.TemporaryDirectory() as tmp:
            result = assets.build(plan, "brief.docx", Path(tmp), run_binary=False)
            script = result.script_path.read_text()
            self.assertIn('cd "$(dirname "$0")"', script)
            self.assertNotIn(tmp, script)

    def test_no_asset_campaign_is_skipped(self):
        import dataclasses
        campaign = dataclasses.replace(
            self.campaigns["ai-devtools"],
            asset=model.AssetSpec(kind="none", template="one_pager", filename=""),
        )
        self.assertIsNone(assets.plan_for(make_prospect(), campaign))
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(assets.SKIPPED, assets.build(None, "", Path(tmp)).status)


class TestOutputs(unittest.TestCase):
    def setUp(self):
        self.campaign = model.load_campaigns(CAMPAIGNS)["ai-devtools"]

    def test_eml_carries_headers_and_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = outputs.write_eml(
                path=Path(tmp) / "a.eml", campaign=self.campaign, prospect=make_prospect(),
                subject="hello", body="body text\n", touch_id="t1", day=0,
                attachment=None, asset_status="planned",
            )
            message = email.message_from_bytes(path.read_bytes())
            self.assertEqual("hello", message["Subject"])
            self.assertEqual("t1", message["X-Touch"])
            self.assertEqual("ai-devtools", message["X-Campaign"])
            self.assertIn("dev@example.com", message["To"])

    def test_eml_inlines_the_attachment(self):
        with tempfile.TemporaryDirectory() as tmp:
            attachment = Path(tmp) / "brief.docx"
            attachment.write_bytes(b"PK\x03\x04 not really a docx")
            path = outputs.write_eml(
                path=Path(tmp) / "a.eml", campaign=self.campaign, prospect=make_prospect(),
                subject="s", body="b", touch_id="t1", day=0,
                attachment=attachment, asset_status="built",
            )
            message = email.message_from_bytes(path.read_bytes())
            names = [part.get_filename() for part in message.walk()]
            self.assertIn("brief.docx", names)


class TestEndToEnd(unittest.TestCase):
    """The shipped example data is a fixture with one row per intended outcome."""

    @staticmethod
    def quietly(*argv: str) -> int:
        """Run the CLI without its progress output polluting the test log."""
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return cli.main(list(argv))

    def run_build(self, tmp: str, *extra: str) -> dict:
        code = self.quietly(
            "build", "--campaigns", str(CAMPAIGNS), "--prospects", str(PROSPECTS),
            "--suppression", str(SUPPRESSION), "--out", tmp, "--run-id", "test",
            "--allow-placeholder-sender", *extra,
        )
        self.assertEqual(0, code)
        return json.loads((Path(tmp) / "test" / "manifest.json").read_text())

    def test_example_data_produces_the_seeded_outcomes(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary = self.run_build(tmp)["summary"]
            self.assertEqual(14, summary["considered"])
            self.assertEqual(7, summary["sendable"])
            self.assertEqual(1, summary["needs_research"])
            self.assertEqual(3, summary["held"])
            self.assertEqual(3, summary["blocked"])
            self.assertEqual(27, summary["emails_rendered"])

    def test_every_artefact_is_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.run_build(tmp)
            run = Path(tmp) / "test"
            for name in ("import.csv", "needs-research.csv", "excluded.csv", "manifest.json"):
                self.assertTrue((run / name).exists(), name)
            self.assertTrue(list(run.glob("emails/*/t1/*.eml")))
            self.assertTrue(list(run.glob("assets/*/*.batch.json")))

    def test_no_draft_is_written_for_a_withheld_row(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.run_build(tmp)
            drafts = [p.name for p in (Path(tmp) / "test").glob("emails/**/*.eml")]
            for withheld in ("derek", "info-bigcorp", "leah", "jonas", "elena", "alice", "hiro"):
                self.assertFalse([d for d in drafts if d.startswith(withheld)], withheld)

    def test_import_csv_has_one_row_per_sendable_prospect(self):
        import csv as csv_module
        with tempfile.TemporaryDirectory() as tmp:
            self.run_build(tmp)
            with (Path(tmp) / "test" / "import.csv").open() as handle:
                rows = list(csv_module.DictReader(handle))
            self.assertEqual(7, len(rows))
            self.assertIn("t1_subject", rows[0])
            self.assertTrue(all(row["t1_body"] for row in rows))

    def test_campaign_filter_narrows_the_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary = self.run_build(tmp, "--campaign", "oss-maintainers")["summary"]
            self.assertEqual(1, summary["sendable"])

    def test_build_refuses_placeholder_sender_without_the_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(2, self.quietly(
                "build", "--campaigns", str(CAMPAIGNS), "--prospects", str(PROSPECTS),
                "--suppression", str(SUPPRESSION), "--out", tmp,
            ))

    def test_validate_passes_on_shipped_config(self):
        self.assertEqual(0, self.quietly(
            "validate", "--campaigns", str(CAMPAIGNS),
            "--prospects", str(PROSPECTS), "--suppression", str(SUPPRESSION),
        ))

    def test_package_exposes_no_send_path(self):
        """The pipeline must have no way to transmit mail. Guard it in code."""
        import pipeline
        source = "\n".join(
            (ROOT / "pipeline" / f"{name}.py").read_text() for name in pipeline.__all__
        )
        for forbidden in ("smtplib", "sendmail", "send_message(", "SMTP("):
            self.assertNotIn(forbidden, source, f"{forbidden} must not appear in the pipeline")


if __name__ == "__main__":
    unittest.main()
