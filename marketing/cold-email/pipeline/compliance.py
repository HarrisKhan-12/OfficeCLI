"""Compliance and list-hygiene gating.

Every prospect passes through :func:`evaluate` before a single byte of copy is
rendered. The gate is deliberately conservative: it is easier to release a held
row after a human looks at it than to un-send an email.

NOT LEGAL ADVICE. The jurisdiction tables encode a defensible default posture,
not a legal opinion. Have counsel confirm before you send at volume, and read
playbook/04-compliance.md for what each regime actually demands.
"""

from __future__ import annotations

from dataclasses import dataclass

from .model import Campaign, Prospect, Suppression

# --- outcomes ---------------------------------------------------------------

SEND = "send"
HOLD = "hold"  # legally gated; a human must supply a basis
BLOCK = "block"  # never contact
RESEARCH = "research"  # personalization is too thin to send


@dataclass(frozen=True)
class Decision:
    status: str
    code: str
    reason: str

    @property
    def sendable(self) -> bool:
        return self.status == SEND


# --- jurisdiction tables ----------------------------------------------------

# GDPR/UK GDPR/FADP: B2B cold email is workable under legitimate interest, but
# the basis has to be documented and objection honoured. ePrivacy transposition
# is stricter in some member states than others.
_EEA = {
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR",
    "HU", "IE", "IT", "LV", "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK",
    "SI", "ES", "SE", "IS", "LI", "NO",
}
DOCUMENTED_BASIS_REQUIRED = _EEA | {"GB", "CH"}
BASES_FOR_DOCUMENTED = {"legitimate_interest", "express_consent", "existing_relationship"}

# CASL (CA), Spam Act (AU) and Japan's opt-in rule do not recognise anything
# resembling legitimate interest. Consent — express or implied — or nothing.
CONSENT_REQUIRED = {"CA", "AU", "JP"}
BASES_FOR_CONSENT = {"express_consent", "implied_consent", "existing_relationship"}

ALL_VALID_BASES = BASES_FOR_DOCUMENTED | BASES_FOR_CONSENT

# Role accounts: bad deliverability signal, frequently a shared inbox, and the
# least defensible thing to cold-email. Blocked unless explicitly allowed.
ROLE_LOCALPARTS = {
    "abuse", "admin", "administrator", "billing", "careers", "compliance",
    "contact", "dpo", "enquiries", "finance", "help", "hello", "hi", "hr",
    "info", "jobs", "legal", "mail", "marketing", "noreply", "no-reply",
    "office", "postmaster", "press", "privacy", "sales", "security", "support",
    "team", "webmaster",
}


def _country_rule(country: str) -> tuple[str, set[str]] | None:
    if country in CONSENT_REQUIRED:
        return "consent", BASES_FOR_CONSENT
    if country in DOCUMENTED_BASIS_REQUIRED:
        return "documented", BASES_FOR_DOCUMENTED
    return None


def missing_required_fields(prospect: Prospect, campaign: Campaign) -> list[str]:
    """Campaign-required merge fields that are absent or blank on this row."""
    return [name for name in campaign.required_fields if not prospect.get(name)]


def evaluate(
    prospect: Prospect,
    campaign: Campaign,
    suppression: Suppression,
    *,
    allow_role_accounts: bool = False,
) -> Decision:
    """Decide whether this prospect may receive this campaign.

    Order matters: hard blocks are checked before soft ones so the reported
    reason is always the most serious one, not merely the first detected.
    """
    if not prospect.has_valid_email():
        return Decision(BLOCK, "invalid_email", f"not a usable address: {prospect.get('email')!r}")

    hit = suppression.match(prospect)
    if hit is not None:
        detail = f" ({hit.reason})" if hit.reason else ""
        return Decision(BLOCK, "suppressed", f"on the suppression list by {hit.kind}{detail}")

    localpart = prospect.email.split("@", 1)[0]
    if not allow_role_accounts and localpart in ROLE_LOCALPARTS:
        return Decision(
            BLOCK, "role_account", f"'{localpart}@' is a role account — pass --allow-role-accounts to override"
        )

    country = prospect.country
    if not country:
        return Decision(HOLD, "unknown_country", "no country on the row, so no jurisdiction can be applied")

    rule = _country_rule(country)
    if rule is not None:
        regime, acceptable = rule
        basis = prospect.get("consent_basis").lower()
        if not basis:
            label = "opt-in consent" if regime == "consent" else "a documented lawful basis"
            return Decision(
                HOLD,
                f"{regime}_basis_missing",
                f"{country} requires {label}; consent_basis is empty",
            )
        if basis not in ALL_VALID_BASES:
            return Decision(
                HOLD,
                "basis_unrecognised",
                f"consent_basis {basis!r} is not one of {sorted(ALL_VALID_BASES)}",
            )
        if basis not in acceptable:
            return Decision(
                HOLD,
                "basis_insufficient",
                f"{country} does not accept {basis!r}; needs one of {sorted(acceptable)}",
            )

    gaps = missing_required_fields(prospect, campaign)
    if gaps:
        return Decision(
            RESEARCH,
            "insufficient_personalization",
            f"missing {', '.join(gaps)} — research the row or drop it",
        )

    return Decision(SEND, "ok", "")


def footer_for(campaign: Campaign) -> str:
    """The compliance footer appended to every rendered body.

    CAN-SPAM requires a real postal address and a working opt-out in every
    commercial message. This is appended by the pipeline, not left to the copy,
    precisely so nobody can forget it.
    """
    sender = campaign.sender
    return (
        f"{sender.unsubscribe_line}\n"
        f"{sender.company_legal_name} · {sender.postal_address}"
    )
