"""Data model and loaders for the cold-email pipeline.

Stdlib only. Campaign files are TOML (``tomllib``, Python 3.11+); prospect and
suppression lists are CSV so they round-trip through a spreadsheet.
"""

from __future__ import annotations

import csv
import re
import tomllib
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

SCHEMA_VERSION = 1

# Mirrors assets.TEMPLATE_KINDS. Duplicated rather than imported to keep this
# module dependency-free; assets.py asserts the two agree at import time.
TEMPLATE_KINDS = {"one_pager": "docx", "mini_deck": "pptx"}

# Columns a prospect CSV may carry. Unknown columns are kept and exposed to
# templates as merge fields, so a campaign can invent its own without a code
# change; these are simply the ones the pipeline itself reasons about.
KNOWN_COLUMNS = (
    "email",
    "first_name",
    "last_name",
    "title",
    "company",
    "domain",
    "country",
    "campaign",
    "signal_reference",
    "signal_quote",
    "signal_url",
    "current_stack",
    "use_case",
    "consent_basis",
    "notes",
)

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ConfigError(Exception):
    """Raised when a campaign or data file is structurally unusable."""


def slugify(value: str, *, max_len: int = 40) -> str:
    """Lowercase ASCII slug safe for use in a filename."""
    normalized = unicodedata.normalize("NFKD", value or "")
    ascii_only = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_only).strip("-").lower()
    return (slug[:max_len].rstrip("-")) or "prospect"


@dataclass(frozen=True)
class Touch:
    """One email in a sequence."""

    id: str
    day: int
    subject: str
    body: str


@dataclass(frozen=True)
class Sender:
    name: str
    email: str
    reply_to: str
    company_legal_name: str
    postal_address: str
    unsubscribe_line: str

    @property
    def first_name(self) -> str:
        return (self.name or "").split(" ")[0]

    def unconfigured_fields(self) -> list[str]:
        """Fields still holding the shipped REPLACE ME placeholder."""
        return [
            name
            for name in (
                "name",
                "email",
                "reply_to",
                "company_legal_name",
                "postal_address",
            )
            if "REPLACE ME" in (getattr(self, name) or "").upper()
            or "REPLACE-ME" in (getattr(self, name) or "").upper()
        ]


@dataclass(frozen=True)
class AssetSpec:
    """How to build the personalized attachment for a campaign."""

    kind: str  # docx | pptx | none
    template: str  # one_pager | mini_deck
    filename: str  # may contain merge fields

    VALID_KINDS = ("docx", "pptx", "none")
    VALID_TEMPLATES = ("one_pager", "mini_deck")


@dataclass(frozen=True)
class Campaign:
    id: str
    name: str
    segment: str
    required_fields: tuple[str, ...]
    sender: Sender
    asset: AssetSpec
    touches: tuple[Touch, ...]
    source_path: Path

    def touch(self, touch_id: str) -> Touch:
        for t in self.touches:
            if t.id == touch_id:
                return t
        raise ConfigError(
            f"campaign '{self.id}' has no touch '{touch_id}' "
            f"(has: {', '.join(t.id for t in self.touches)})"
        )


@dataclass
class Prospect:
    """One row of the prospect CSV, plus its provenance."""

    row: dict[str, str]
    row_number: int
    source_path: Path

    def get(self, key: str, default: str = "") -> str:
        return (self.row.get(key) or "").strip() or default

    @property
    def email(self) -> str:
        return self.get("email").lower()

    @property
    def campaign_id(self) -> str:
        return self.get("campaign")

    @property
    def domain(self) -> str:
        explicit = self.get("domain").lower()
        if explicit:
            return explicit
        _, _, tail = self.email.partition("@")
        return tail

    @property
    def country(self) -> str:
        return self.get("country").upper()

    def has_valid_email(self) -> bool:
        return bool(_EMAIL_RE.match(self.email))


@dataclass(frozen=True)
class SuppressionEntry:
    value: str
    kind: str  # email | domain
    reason: str


@dataclass
class Suppression:
    """Emails and domains that must never be contacted."""

    emails: dict[str, SuppressionEntry] = field(default_factory=dict)
    domains: dict[str, SuppressionEntry] = field(default_factory=dict)

    def match(self, prospect: Prospect) -> SuppressionEntry | None:
        hit = self.emails.get(prospect.email)
        if hit:
            return hit
        return self.domains.get(prospect.domain)

    def __len__(self) -> int:
        return len(self.emails) + len(self.domains)


def load_campaign(path: Path) -> Campaign:
    """Parse and structurally validate one campaign TOML file."""
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{path}: invalid TOML — {exc}") from exc

    schema = data.get("schema")
    if schema != SCHEMA_VERSION:
        raise ConfigError(
            f"{path}: schema {schema!r}, this pipeline speaks schema {SCHEMA_VERSION}"
        )

    for key in ("id", "name", "segment"):
        if not data.get(key):
            raise ConfigError(f"{path}: missing required key '{key}'")

    sender_raw = data.get("sender")
    if not isinstance(sender_raw, dict):
        raise ConfigError(f"{path}: missing [sender] table")
    missing = [
        k
        for k in (
            "name",
            "email",
            "reply_to",
            "company_legal_name",
            "postal_address",
            "unsubscribe_line",
        )
        if not sender_raw.get(k)
    ]
    if missing:
        # postal_address and unsubscribe_line are CAN-SPAM load-bearing, not cosmetic.
        raise ConfigError(f"{path}: [sender] missing {', '.join(missing)}")
    sender = Sender(**{k: str(sender_raw[k]) for k in sender_raw if k in Sender.__annotations__})

    asset_raw = data.get("asset") or {"kind": "none", "template": "one_pager", "filename": ""}
    kind = str(asset_raw.get("kind", "none"))
    template = str(asset_raw.get("template", "one_pager"))
    if kind not in AssetSpec.VALID_KINDS:
        raise ConfigError(f"{path}: [asset] kind must be one of {AssetSpec.VALID_KINDS}, got {kind!r}")
    if kind != "none" and template not in AssetSpec.VALID_TEMPLATES:
        raise ConfigError(
            f"{path}: [asset] template must be one of {AssetSpec.VALID_TEMPLATES}, got {template!r}"
        )
    if kind != "none" and TEMPLATE_KINDS.get(template) != kind:
        raise ConfigError(
            f"{path}: [asset] template '{template}' emits "
            f"{TEMPLATE_KINDS.get(template)}, but kind is '{kind}'"
        )
    if kind != "none" and not asset_raw.get("filename"):
        raise ConfigError(f"{path}: [asset] needs a filename when kind is not 'none'")
    asset = AssetSpec(kind=kind, template=template, filename=str(asset_raw.get("filename", "")))

    touches_raw = data.get("touch") or []
    if not touches_raw:
        raise ConfigError(f"{path}: campaign has no [[touch]] entries")
    touches: list[Touch] = []
    seen_ids: set[str] = set()
    for index, raw in enumerate(touches_raw, start=1):
        for key in ("id", "subject", "body"):
            if not raw.get(key):
                raise ConfigError(f"{path}: touch #{index} missing '{key}'")
        touch_id = str(raw["id"])
        if touch_id in seen_ids:
            raise ConfigError(f"{path}: duplicate touch id '{touch_id}'")
        seen_ids.add(touch_id)
        touches.append(
            Touch(
                id=touch_id,
                day=int(raw.get("day", 0)),
                subject=str(raw["subject"]).strip(),
                body=str(raw["body"]).strip(),
            )
        )
    touches.sort(key=lambda t: t.day)

    required = tuple(str(f) for f in data.get("required_fields", ()))
    return Campaign(
        id=str(data["id"]),
        name=str(data["name"]),
        segment=str(data["segment"]),
        required_fields=required,
        sender=sender,
        asset=asset,
        touches=tuple(touches),
        source_path=path,
    )


def load_campaigns(directory: Path) -> dict[str, Campaign]:
    """Load every *.toml in a directory, keyed by campaign id."""
    campaigns: dict[str, Campaign] = {}
    for path in sorted(directory.glob("*.toml")):
        campaign = load_campaign(path)
        if campaign.id in campaigns:
            raise ConfigError(
                f"duplicate campaign id '{campaign.id}' in {path} and "
                f"{campaigns[campaign.id].source_path}"
            )
        campaigns[campaign.id] = campaign
    if not campaigns:
        raise ConfigError(f"no campaign .toml files found in {directory}")
    return campaigns


def load_prospects(path: Path) -> list[Prospect]:
    """Read the prospect CSV. Row numbers are 1-based over data rows."""
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ConfigError(f"{path}: empty prospect file")
        if "email" not in reader.fieldnames:
            raise ConfigError(f"{path}: prospect CSV needs an 'email' column")
        return [
            Prospect(row=row, row_number=number, source_path=path)
            for number, row in enumerate(reader, start=1)
        ]


def load_suppression(path: Path | None) -> Suppression:
    """Read the suppression list. A missing file is an empty list, not an error."""
    suppression = Suppression()
    if path is None or not path.exists():
        return suppression
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            value = (row.get("value") or "").strip().lower()
            if not value:
                continue
            kind = (row.get("kind") or "email").strip().lower()
            entry = SuppressionEntry(
                value=value, kind=kind, reason=(row.get("reason") or "").strip()
            )
            if kind == "domain":
                suppression.domains[value] = entry
            else:
                suppression.emails[value] = entry
    return suppression
