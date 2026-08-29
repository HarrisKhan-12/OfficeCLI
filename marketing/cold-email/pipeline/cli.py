"""Command-line entry point: `python3 -m pipeline <command>`.

Commands
    validate   Static checks on campaigns and data. Sends nothing, writes nothing.
    build      Render a full run into an output directory. Still sends nothing.
    report     Summarise a previous run from its manifest.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import assets, compliance, outputs, render
from .model import Campaign, ConfigError, Prospect, load_campaigns, load_prospects, load_suppression, slugify

HERE = Path(__file__).resolve().parent.parent
DEFAULT_CAMPAIGNS = HERE / "campaigns"
DEFAULT_PROSPECTS = HERE / "data" / "prospects.example.csv"
DEFAULT_SUPPRESSION = HERE / "data" / "suppression.example.csv"
DEFAULT_OUT = HERE / "out"


def _resolve_asset_filename(prospect: Prospect, campaign: Campaign) -> str:
    """Fill the campaign's filename template. Falls back to a slug if it can't."""
    if campaign.asset.kind == "none":
        return ""
    context = render.build_context(prospect, campaign)
    try:
        return render.render(campaign.asset.filename, context, where="asset filename")
    except render.RenderError:
        return f"OfficeCLI-{slugify(prospect.email)}.{campaign.asset.kind}"


def cmd_validate(args: argparse.Namespace) -> int:
    """Everything checkable without producing output."""
    problems: list[str] = []
    notes: list[str] = []

    campaigns = load_campaigns(args.campaigns)
    print(f"campaigns: {len(campaigns)} loaded from {args.campaigns}")

    for campaign in campaigns.values():
        problems.extend(render.lint_campaign(campaign))
        unconfigured = campaign.sender.unconfigured_fields()
        if unconfigured:
            notes.append(
                f"{campaign.id}: [sender] still on placeholders ({', '.join(unconfigured)})"
            )
    prospects = load_prospects(args.prospects)
    suppression = load_suppression(args.suppression)
    print(f"prospects: {len(prospects)} rows from {args.prospects}")
    print(f"suppression: {len(suppression)} entries")

    unknown_campaigns = sorted(
        {p.campaign_id for p in prospects if p.campaign_id and p.campaign_id not in campaigns}
    )
    for missing in unknown_campaigns:
        problems.append(f"prospects reference unknown campaign '{missing}'")
    for prospect in prospects:
        if not prospect.campaign_id:
            problems.append(f"row {prospect.row_number} ({prospect.email}) has no campaign")

    tally: dict[str, int] = {}
    for prospect in prospects:
        campaign = campaigns.get(prospect.campaign_id)
        if campaign is None:
            continue
        decision = compliance.evaluate(
            prospect, campaign, suppression, allow_role_accounts=args.allow_role_accounts
        )
        tally[decision.status] = tally.get(decision.status, 0) + 1

    print("\nprojected outcomes:")
    for status in (compliance.SEND, compliance.RESEARCH, compliance.HOLD, compliance.BLOCK):
        print(f"  {status:9s} {tally.get(status, 0)}")

    if notes:
        print("\nnotes:")
        for note in notes:
            print(f"  · {note}")
    if problems:
        print("\nproblems:")
        for problem in problems:
            print(f"  ✗ {problem}")
        return 1
    print("\nno problems found")
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    """Render a run. Writes drafts and assets; sends nothing."""
    campaigns = load_campaigns(args.campaigns)
    prospects = load_prospects(args.prospects)
    suppression = load_suppression(args.suppression)

    unconfigured = {
        c.id: c.sender.unconfigured_fields() for c in campaigns.values() if c.sender.unconfigured_fields()
    }
    if unconfigured and not args.allow_placeholder_sender:
        print("refusing to build: [sender] is still on shipped placeholders.\n", file=sys.stderr)
        for campaign_id, fields in unconfigured.items():
            print(f"  {campaign_id}: {', '.join(fields)}", file=sys.stderr)
        print(
            "\nFill them in, or pass --allow-placeholder-sender to render a sample run.",
            file=sys.stderr,
        )
        return 2

    run_id = args.run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = args.out / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    want_assets = not args.no_assets
    binary_present = assets.binary_available()
    if want_assets and not binary_present:
        message = f"'{assets.BINARY}' is not on PATH — assets will be planned, not built"
        if args.require_assets:
            print(f"refusing to build: {message}", file=sys.stderr)
            return 2
        print(f"note: {message}")

    records: list[outputs.RunRecord] = []
    by_row: dict[int, Prospect] = {p.row_number: p for p in prospects}
    considered = 0

    for prospect in prospects:
        if args.campaign and prospect.campaign_id != args.campaign:
            continue
        if args.limit and considered >= args.limit:
            break
        considered += 1

        campaign = campaigns.get(prospect.campaign_id)
        if campaign is None:
            records.append(outputs.RunRecord(
                prospect.row_number, prospect.email, prospect.campaign_id,
                compliance.BLOCK, "unknown_campaign",
                f"no campaign named '{prospect.campaign_id}'",
            ))
            continue

        decision = compliance.evaluate(
            prospect, campaign, suppression, allow_role_accounts=args.allow_role_accounts
        )
        record = outputs.RunRecord(
            prospect.row_number, prospect.email, campaign.id,
            decision.status, decision.code, decision.reason,
        )
        if not decision.sendable:
            records.append(record)
            continue

        # --- attachment first: the copy quotes its command count -------------
        asset_filename = _resolve_asset_filename(prospect, campaign)
        asset_result = assets.build(
            assets.plan_for(prospect, campaign) if want_assets else None,
            asset_filename,
            run_dir / "assets" / campaign.id,
            run_binary=binary_present,
        )
        record.asset_status = asset_result.status
        record.asset_file = asset_result.filename
        record.asset_commands = asset_result.command_count

        # --- then the copy ---------------------------------------------------
        footer = compliance.footer_for(campaign)
        slug = slugify(prospect.email)
        try:
            for touch in campaign.touches:
                email = render.render_touch(
                    prospect, campaign, touch,
                    footer=footer,
                    asset_filename=asset_result.filename,
                    asset_command_count=asset_result.command_count,
                )
                record.touches.append({
                    "id": email.touch_id, "day": email.day,
                    "subject": email.subject, "body": email.body,
                })
                if not args.no_emails:
                    outputs.write_eml(
                        path=run_dir / "emails" / campaign.id / touch.id / f"{slug}.eml",
                        campaign=campaign, prospect=prospect,
                        subject=email.subject, body=email.body,
                        touch_id=touch.id, day=touch.day,
                        # Only the first touch carries the attachment, and only
                        # when the operator has accepted the deliverability cost.
                        attachment=(
                            None if args.no_attach
                            else asset_result.path if touch is campaign.touches[0]
                            else None
                        ),
                        asset_status=asset_result.status,
                    )
        except render.RenderError as exc:
            record.status = compliance.RESEARCH
            record.code = "unresolved_merge_field"
            record.reason = f"missing {', '.join(exc.missing)}"
            record.touches.clear()

        records.append(record)

    # --- artefacts -----------------------------------------------------------
    sendable = [r for r in records if r.status == compliance.SEND]
    research = [r for r in records if r.status == compliance.RESEARCH]
    excluded = [r for r in records if r.status in (compliance.HOLD, compliance.BLOCK)]

    summary = {
        "run_id": run_id,
        "considered": considered,
        "sendable": len(sendable),
        "needs_research": len(research),
        "held": sum(1 for r in excluded if r.status == compliance.HOLD),
        "blocked": sum(1 for r in excluded if r.status == compliance.BLOCK),
        "emails_rendered": sum(len(r.touches) for r in sendable),
        "assets_built": sum(1 for r in sendable if r.asset_status == assets.BUILT),
        "assets_planned": sum(1 for r in sendable if r.asset_status == assets.PLANNED),
        "officecli_available": binary_present,
        "attachments_on_drafts": not args.no_attach,
    }

    outputs.write_import_csv(run_dir / "import.csv", sendable, by_row)
    outputs.write_needs_research(run_dir / "needs-research.csv", research, by_row)
    outputs.write_exclusions(run_dir / "excluded.csv", excluded, by_row)
    outputs.write_manifest(run_dir / "manifest.json", summary=summary, records=records)

    print(f"\nrun {run_id} → {run_dir}")
    for key, value in summary.items():
        if key != "run_id":
            print(f"  {key:20s} {value}")
    print("\nNothing was sent. Review the drafts, then import import.csv into your sender.")
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    manifest_path = args.run_dir / "manifest.json"
    if not manifest_path.exists():
        print(f"no manifest at {manifest_path}", file=sys.stderr)
        return 2
    payload = json.loads(manifest_path.read_text())
    print(f"run {payload['summary'].get('run_id')} — generated {payload['generated_at']}")
    for key, value in payload["summary"].items():
        if key != "run_id":
            print(f"  {key:20s} {value}")
    reasons: dict[str, int] = {}
    for record in payload["records"]:
        if record["status"] != compliance.SEND:
            reasons[record["code"]] = reasons.get(record["code"], 0) + 1
    if reasons:
        print("\nwithheld by reason:")
        for code, count in sorted(reasons.items(), key=lambda kv: -kv[1]):
            print(f"  {code:30s} {count}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python3 -m pipeline",
        description="Render reviewable cold-email drafts with OfficeCLI-generated attachments. "
                    "This tool never sends email.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def shared(p: argparse.ArgumentParser) -> None:
        p.add_argument("--campaigns", type=Path, default=DEFAULT_CAMPAIGNS)
        p.add_argument("--prospects", type=Path, default=DEFAULT_PROSPECTS)
        p.add_argument("--suppression", type=Path, default=DEFAULT_SUPPRESSION)
        p.add_argument("--allow-role-accounts", action="store_true",
                       help="contact info@/sales@ style addresses (default: blocked)")

    validate = sub.add_parser("validate", help="static checks; writes nothing")
    shared(validate)
    validate.set_defaults(func=cmd_validate)

    build = sub.add_parser("build", help="render a run into --out")
    shared(build)
    build.add_argument("--out", type=Path, default=DEFAULT_OUT)
    build.add_argument("--run-id", help="name the run directory (default: UTC timestamp)")
    build.add_argument("--campaign", help="only this campaign id")
    build.add_argument("--limit", type=int, help="stop after N considered rows")
    build.add_argument("--no-assets", action="store_true", help="skip attachment generation")
    build.add_argument("--require-assets", action="store_true",
                       help="fail unless the officecli binary is available")
    build.add_argument("--no-emails", action="store_true", help="skip .eml drafts, write CSV only")
    build.add_argument("--no-attach", action="store_true",
                       help="build assets but leave them off the drafts — see playbook/03-deliverability.md "
                            "on why cold touch 1 usually should not carry an Office attachment")
    build.add_argument("--allow-placeholder-sender", action="store_true",
                       help="render even though [sender] is unfilled (sample runs only)")
    build.set_defaults(func=cmd_build)

    report = sub.add_parser("report", help="summarise a previous run")
    report.add_argument("run_dir", type=Path)
    report.set_defaults(func=cmd_report)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
