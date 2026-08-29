# 4. Compliance

> **This is not legal advice.** It is the reasoning behind the defaults encoded
> in `pipeline/compliance.py`, written by engineers, not lawyers. Before you
> send at volume, have counsel confirm it for the jurisdictions you actually
> touch. The cost of that conversation is trivial next to a CASL penalty.

Cold B2B email is lawful in most of the world and tightly conditioned
everywhere. The conditions differ enough by country that "we'll just send it"
is a genuine liability, which is why the pipeline gates on jurisdiction before
it renders a single word.

## What the gate does

Every row passes through `compliance.evaluate()` before rendering. Four
outcomes:

| Outcome | Meaning | Where it lands |
|---|---|---|
| `send` | Cleared | `import.csv` |
| `hold` | Legally gated — needs a human to supply a basis | `excluded.csv` |
| `block` | Never contact | `excluded.csv` |
| `research` | Personalization too thin to send | `needs-research.csv` |

Hard blocks are evaluated before soft ones, so a suppressed row always reports
"suppressed" rather than whichever check happened to run first. Held rows are
recoverable — fill in `consent_basis` and re-run. Blocked rows are not.

## The regimes

### United States — CAN-SPAM

No opt-in required. What is required, in every commercial message:

- Accurate `From`, `Reply-To` and routing information
- A subject line that is not misleading
- **A real physical postal address**
- A clear opt-out, honoured within 10 business days

The pipeline appends the address and opt-out line to every rendered body
automatically, and `model.load_campaign()` refuses to load a campaign whose
`[sender]` lacks a `postal_address`. That is deliberate: it is the requirement
teams most often forget, and penalties run over $50,000 per email.

### EU/EEA and UK — GDPR, UK GDPR, ePrivacy

A named person's work email address is personal data. You need a lawful basis;
for B2B outreach that is normally **legitimate interest** (Art 6(1)(f)), which
obliges you to:

- Complete and keep a Legitimate Interests Assessment before sending
- Provide an Art 14 privacy notice (a link in the footer is the usual form)
- Honour objections immediately and permanently
- Be able to show, on request, where you got the address

The pipeline holds any EEA/UK/CH row until `consent_basis` is populated with
`legitimate_interest`, `express_consent` or `existing_relationship`.

**Sharp edge worth knowing:** ePrivacy is transposed nationally, and some
member states are much stricter than this tier implies. Germany's UWG §7 treats
unsolicited B2B email advertising as requiring prior consent in practice, and
Italy is comparably strict. If you plan real volume into DE or IT, move them:

```python
# pipeline/compliance.py
CONSENT_REQUIRED = {"CA", "AU", "JP", "DE", "IT"}
```

That single edit reclassifies them and the gate follows.

### Canada — CASL

The strictest regime you are likely to encounter. Consent is required **before**
sending, and CASL recognises nothing resembling legitimate interest.

- **Express consent** — they opted in.
- **Implied consent** — their business address is conspicuously published
  without a statement refusing unsolicited mail, *and* your message relates to
  their role. This is the basis most cold outreach to Canada relies on, and it
  is narrower than people assume.

Penalties reach CAD $10M for a business. The pipeline holds every `CA` row and
explicitly rejects `legitimate_interest` there, because accepting it would be
wrong — there is a test for this in `tests/test_pipeline.py`.

### Australia and Japan

**Australia (Spam Act 2003)** — express or inferred consent. Inferred consent
covers a conspicuously published business address relevant to the recipient's
role. Sender identification and a functional unsubscribe are mandatory.

**Japan (Act on Specified Commercial Transactions)** — opt-in by default, with
an exception for addresses published publicly for business purposes.

Both are gated as consent-required.

## Consent bases

Set `consent_basis` per row. Recognised values:

| Value | Accepted where | Means |
|---|---|---|
| `express_consent` | Everywhere | They opted in. Record when and how. |
| `implied_consent` | CA, AU, JP | Conspicuously published address, role-relevant message. |
| `existing_relationship` | Everywhere | Prior customer/enquiry. Record it. |
| `legitimate_interest` | EEA, UK, CH | LIA completed and on file. Not valid under CASL. |

An unrecognised value is held rather than passed — a typo shouldn't become a
send.

## Suppression

`data/suppression.csv` is checked before anything else. Two kinds:

```csv
value,kind,reason,added
someone@example.com,email,replied 'no' 2026-02-11,2026-02-11
example.com,domain,legal requested no contact,2026-01-04
```

Operating rules:

1. **Same-day entry.** Every "no", bounce and unsubscribe goes in immediately.
2. **Domain-level when asked.** If anyone's legal team asks, suppress the whole
   domain, not the individual.
3. **Never expires.** Suppression is permanent. Do not "re-engage" a
   suppression list — that is the single fastest route to a complaint.
4. **Version it.** Keep the file in git so you can prove when someone was
   added.

## Record keeping

Every run writes `manifest.json` with a per-row decision, code and reason. Keep
these. If a regulator or an angry recipient asks why they were contacted, the
manifest is the answer, and it is much better than reconstructing it from
memory.

## Things that are never acceptable

- Emailing anyone on the suppression list, for any reason
- Ignoring an opt-out, or making someone ask twice
- Faking `Re:` or `Fwd:` to imply a prior conversation
- Scraping addresses from sources that prohibit it, or buying lists
- Sending to personal addresses (`@gmail.com`) for B2B outreach
- Sending from `officecli.ai` — see [03-deliverability.md](03-deliverability.md)
