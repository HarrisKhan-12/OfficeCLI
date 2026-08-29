"""Merge-field rendering.

A deliberately small template language: ``{{field}}`` and nothing else. No
conditionals, no loops, no filters, and above all **no fallback values** — a
fallback is how "Hi {{first_name}}" becomes "Hi there" and the whole email
starts smelling like a mail merge.

If a referenced field is missing or blank, rendering raises. The caller routes
that row to needs-research.csv instead of sending it.
"""

from __future__ import annotations

import re
import textwrap
from dataclasses import dataclass

from .model import Campaign, Prospect, Touch, slugify

_FIELD_RE = re.compile(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}")

# Fields the pipeline computes rather than reading from the CSV.
COMPUTED_FIELDS = (
    "sender_name",
    "sender_first_name",
    "sender_email",
    "company_legal_name",
    "postal_address",
    "unsubscribe_line",
    "company_slug",
    "signal_slug",
    "asset_filename",
    "asset_noun",
    "asset_command_count",
)


class RenderError(Exception):
    """Raised when a template references something that cannot be filled."""

    def __init__(self, missing: list[str], where: str):
        self.missing = missing
        self.where = where
        super().__init__(f"{where}: unresolved merge fields — {', '.join(missing)}")


@dataclass(frozen=True)
class RenderedEmail:
    touch_id: str
    day: int
    subject: str
    body: str
    asset_filename: str


def referenced_fields(template: str) -> list[str]:
    """Every distinct merge field a template mentions, in first-seen order."""
    seen: dict[str, None] = {}
    for match in _FIELD_RE.finditer(template):
        seen.setdefault(match.group(1), None)
    return list(seen)


def build_context(
    prospect: Prospect,
    campaign: Campaign,
    *,
    asset_filename: str = "",
    asset_command_count: int = 0,
) -> dict[str, str]:
    """CSV columns plus everything the pipeline derives."""
    context: dict[str, str] = {
        key: (value or "").strip() for key, value in prospect.row.items() if key
    }

    sender = campaign.sender
    company = context.get("company", "")
    identity = company or context.get("first_name", "") or prospect.email.split("@")[0]

    context.update(
        {
            "sender_name": sender.name,
            "sender_first_name": sender.first_name,
            "sender_email": sender.email,
            "company_legal_name": sender.company_legal_name,
            "postal_address": sender.postal_address,
            "unsubscribe_line": sender.unsubscribe_line,
            "company_slug": slugify(identity),
            "signal_slug": slugify(context.get("signal_reference", "") or identity),
            "asset_filename": asset_filename,
            "asset_noun": {"docx": "one-pager", "pptx": "deck", "none": ""}[campaign.asset.kind],
            "asset_command_count": str(asset_command_count) if asset_command_count else "",
        }
    )
    return context


def render(template: str, context: dict[str, str], *, where: str) -> str:
    """Substitute merge fields, raising if any resolve to nothing."""
    missing = [
        name
        for name in referenced_fields(template)
        if not (context.get(name) or "").strip()
    ]
    if missing:
        raise RenderError(missing, where)
    return _FIELD_RE.sub(lambda m: context[m.group(1)].strip(), template)


def reflow(text: str, width: int = 78) -> str:
    """Re-wrap prose paragraphs after substitution.

    Copy is authored with hard line breaks, but merge fields change every line's
    length, so the authored wraps go ragged the moment a long company name lands
    in them. Paragraphs containing any indented line are treated as
    preformatted (command listings, comparison tables) and passed through
    untouched.
    """
    out: list[str] = []
    for paragraph in text.split("\n\n"):
        lines = paragraph.split("\n")
        if any(line[:1].isspace() for line in lines if line):
            out.append(paragraph.rstrip())
            continue
        joined = " ".join(line.strip() for line in lines if line.strip())
        if not joined:
            out.append("")
            continue
        out.append(
            textwrap.fill(joined, width=width, break_long_words=False, break_on_hyphens=False)
        )
    return "\n\n".join(out)


def render_touch(
    prospect: Prospect,
    campaign: Campaign,
    touch: Touch,
    *,
    footer: str,
    asset_filename: str = "",
    asset_command_count: int = 0,
) -> RenderedEmail:
    """Render one touch for one prospect, footer included."""
    context = build_context(
        prospect,
        campaign,
        asset_filename=asset_filename,
        asset_command_count=asset_command_count,
    )
    where = f"{campaign.id}/{touch.id} row {prospect.row_number}"
    subject = render(touch.subject, context, where=f"{where} subject")
    body = render(touch.body, context, where=f"{where} body")
    return RenderedEmail(
        touch_id=touch.id,
        day=touch.day,
        subject=" ".join(subject.split()),
        body=f"{reflow(body).rstrip()}\n\n--\n{footer}\n",
        asset_filename=asset_filename,
    )


def lint_campaign(campaign: Campaign) -> list[str]:
    """Static problems in a campaign's copy, found without any prospect data.

    Catches the failure mode where a template quietly depends on a column that
    ``required_fields`` never guarantees — which would otherwise only surface as
    a mystery research-queue entry halfway through a run.
    """
    problems: list[str] = []
    guaranteed = set(campaign.required_fields) | set(COMPUTED_FIELDS)

    if campaign.asset.kind == "none":
        # asset_* fields resolve to empty when there is no attachment.
        guaranteed -= {"asset_filename", "asset_noun", "asset_command_count"}

    for touch in campaign.touches:
        for part, template in (("subject", touch.subject), ("body", touch.body)):
            for name in referenced_fields(template):
                if name not in guaranteed:
                    problems.append(
                        f"{campaign.id}/{touch.id} {part}: {{{{{name}}}}} is used but not in "
                        f"required_fields — rows without it will fall to needs-research"
                    )
        if len(touch.subject) > 60:
            problems.append(
                f"{campaign.id}/{touch.id}: subject is {len(touch.subject)} chars "
                "before merge — mobile clients truncate around 40"
            )

    days = [t.day for t in campaign.touches]
    if len(set(days)) != len(days):
        problems.append(f"{campaign.id}: two touches share a send day {sorted(days)}")

    return problems
