"""Run artefacts.

Everything this module writes is inert. There is deliberately no SMTP client,
no API client and no send function anywhere in this package — the pipeline's
job ends at "reviewable draft on disk". Sending happens in a tool a human is
looking at, from a domain that is not your primary one.

Per run it writes:

    emails/<campaign>/<touch>/<slug>.eml   full RFC-822 draft, attachment inlined
    assets/<campaign>/<slug>.<ext>         the OfficeCLI-generated attachment
    import.csv                             one row per prospect, per-touch columns
    manifest.json                          every decision, for auditing a send
    needs-research.csv                     rows too thin to personalise
    excluded.csv                           blocked and held rows, with reasons
"""

from __future__ import annotations

import csv
import json
import mimetypes
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import format_datetime, formataddr
from pathlib import Path

from .model import Campaign, Prospect

_EXT_TYPES = {
    ".docx": ("application", "vnd.openxmlformats-officedocument.wordprocessingml.document"),
    ".pptx": ("application", "vnd.openxmlformats-officedocument.presentationml.presentation"),
    ".xlsx": ("application", "vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
}


@dataclass
class RunRecord:
    """One prospect's outcome, as written to the manifest."""

    row_number: int
    email: str
    campaign: str
    status: str
    code: str
    reason: str
    asset_status: str = ""
    asset_file: str = ""
    asset_commands: int = 0
    touches: list[dict] = field(default_factory=list)


def _attachment_type(path: Path) -> tuple[str, str]:
    if path.suffix in _EXT_TYPES:
        return _EXT_TYPES[path.suffix]
    guessed, _ = mimetypes.guess_type(path.name)
    if guessed and "/" in guessed:
        major, _, minor = guessed.partition("/")
        return major, minor
    return "application", "octet-stream"


def write_eml(
    *,
    path: Path,
    campaign: Campaign,
    prospect: Prospect,
    subject: str,
    body: str,
    touch_id: str,
    day: int,
    attachment: Path | None,
    asset_status: str,
) -> Path:
    """Write one draft as RFC-822. Never sent by this code — for review only."""
    message = EmailMessage()
    sender = campaign.sender
    message["From"] = formataddr((sender.name, sender.email))
    message["To"] = formataddr(
        (" ".join(x for x in (prospect.get("first_name"), prospect.get("last_name")) if x),
         prospect.email)
    )
    if sender.reply_to and sender.reply_to != sender.email:
        message["Reply-To"] = sender.reply_to
    message["Subject"] = subject
    message["Date"] = format_datetime(datetime.now(timezone.utc))
    # Traceability for the human reviewing the folder. Sending platforms strip these.
    message["X-Campaign"] = campaign.id
    message["X-Touch"] = touch_id
    message["X-Send-Day"] = str(day)
    message["X-Asset-Status"] = asset_status
    message.set_content(body)

    if attachment is not None and attachment.exists():
        major, minor = _attachment_type(attachment)
        message.add_attachment(
            attachment.read_bytes(), maintype=major, subtype=minor, filename=attachment.name
        )

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(message))
    return path


def write_import_csv(path: Path, records: list[RunRecord], prospects: dict[int, Prospect]) -> Path:
    """One row per sendable prospect, with every touch as custom variables.

    This is the shape Instantly / Smartlead / Lemlist expect: the sequence steps
    reference {{t1_subject}}, {{t1_body}} and so on, so the copy that was
    reviewed here is the copy that goes out — the platform never re-templates it.
    """
    max_touches = max((len(r.touches) for r in records), default=0)
    columns = [
        "email", "first_name", "last_name", "company", "domain", "country",
        "campaign", "asset_file", "asset_commands",
    ]
    for index in range(1, max_touches + 1):
        columns += [f"t{index}_day", f"t{index}_subject", f"t{index}_body"]

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for record in records:
            prospect = prospects[record.row_number]
            row = {
                "email": record.email,
                "first_name": prospect.get("first_name"),
                "last_name": prospect.get("last_name"),
                "company": prospect.get("company"),
                "domain": prospect.domain,
                "country": prospect.country,
                "campaign": record.campaign,
                "asset_file": record.asset_file,
                "asset_commands": record.asset_commands or "",
            }
            for index, touch in enumerate(record.touches, start=1):
                row[f"t{index}_day"] = touch["day"]
                row[f"t{index}_subject"] = touch["subject"]
                row[f"t{index}_body"] = touch["body"]
            writer.writerow(row)
    return path


def write_exclusions(path: Path, records: list[RunRecord], prospects: dict[int, Prospect]) -> Path:
    """Blocked and held rows. Held rows are recoverable; blocked ones are not."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["email", "campaign", "status", "code", "reason", "country", "next_step"])
        for record in records:
            prospect = prospects[record.row_number]
            next_step = (
                "supply consent_basis, or drop the row"
                if record.status == "hold"
                else "do not contact"
            )
            writer.writerow([
                record.email, record.campaign, record.status, record.code,
                record.reason, prospect.country, next_step,
            ])
    return path


def write_needs_research(path: Path, records: list[RunRecord], prospects: dict[int, Prospect]) -> Path:
    """Rows that would have gone out generic. Re-import once the gaps are filled."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["email", "campaign", "missing", "signal_url", "notes"])
        for record in records:
            prospect = prospects[record.row_number]
            writer.writerow([
                record.email, record.campaign, record.reason,
                prospect.get("signal_url"), prospect.get("notes"),
            ])
    return path


def write_manifest(path: Path, *, summary: dict, records: list[RunRecord]) -> Path:
    """The audit trail: what was decided about every row, and why."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary": summary,
        "records": [
            {
                "row": r.row_number,
                "email": r.email,
                "campaign": r.campaign,
                "status": r.status,
                "code": r.code,
                "reason": r.reason,
                "asset": {
                    "status": r.asset_status,
                    "file": r.asset_file,
                    "commands": r.asset_commands,
                },
                "touches": [
                    {"id": t["id"], "day": t["day"], "subject": t["subject"],
                     "chars": len(t["body"])}
                    for t in r.touches
                ],
            }
            for r in records
        ],
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path
