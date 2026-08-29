# Cold email for OfficeCLI

An end-to-end outreach pipeline: four researched segments, sequences whose
first touch carries a document **OfficeCLI generated for that specific
prospect**, and a compliance gate that runs before a single word is rendered.

**This tool never sends email.** There is no SMTP client and no API client
anywhere in `pipeline/` — a test asserts it stays that way. It produces
reviewable drafts and a platform import file; a human decides what goes out,
from a sending domain that is not your product domain.

## Quickstart

```bash
cd marketing/cold-email

python3 -m pipeline validate                       # static checks, writes nothing
python3 -m pipeline build --allow-placeholder-sender --no-attach
python3 -m pipeline report out/<run-id>
```

Python 3.11+, standard library only. Nothing to install.

The first real run needs three things done first:

1. Fill in `[sender]` in each `campaigns/*.toml` — the build refuses to run
   while the shipped placeholders are still there.
2. Point `--prospects` at a real, verified list (schema:
   `data/prospects.example.csv`).
3. Read [`playbook/03-deliverability.md`](playbook/03-deliverability.md)
   before sending anything. It is the file that decides whether this works.

## What a run produces

```
out/<run-id>/
├── emails/<campaign>/<touch>/<slug>.eml   full RFC-822 drafts, for review
├── assets/<campaign>/<slug>.docx|.pptx    the generated attachment
│                     <slug>.batch.json    the OfficeCLI batch plan
│                     <slug>.build.sh      a standalone rebuild script
├── import.csv                             one row per prospect, per-touch columns
├── needs-research.csv                     rows too thin to personalise
├── excluded.csv                           blocked and held rows, with reasons
└── manifest.json                          every decision, for auditing a send
```

`import.csv` is the shape Instantly / Smartlead / Lemlist expect: the sequence
steps reference `{{t1_subject}}`, `{{t1_body}}` and so on, so the copy you
reviewed is the copy that goes out — the platform never re-templates it.

## The asset is the argument

Touch 1 references a document built by the product being pitched: the
prospect's own quoted words on page 1, a comparison against their current
stack, and the exact commands to reproduce it on page 2. It is the only claim
in the email a reader can verify without leaving their inbox.

Assets are generated through the batch idiom from the repo's `SKILL.md`:

```bash
officecli create brief.docx
officecli batch brief.docx --input brief.batch.json --json
officecli view brief.docx screenshot -o brief.png
officecli close brief.docx
```

**Without the `officecli` binary on PATH**, the run still writes the batch plan
and a runnable `build.sh` for every prospect and reports `assets_planned`
instead of `assets_built`. Everything else — gating, copy, drafts, CSV — is
unaffected. `--require-assets` turns the missing binary into a hard failure.

⚠️ Office attachments on a cold first touch are a real spam signal. The
recommended posture is `--no-attach` plus a hosted link, attaching only once a
thread is warm. [`playbook/03-deliverability.md`](playbook/03-deliverability.md)
covers the trade-off and how to A/B it.

## The gate

Every row is evaluated before rendering:

| Outcome | Cause | Recoverable |
|---|---|---|
| `block` | Suppressed, role account, or unusable address | No |
| `hold` | Jurisdiction needs a consent basis (CASL, GDPR, AU, JP) | Yes — supply `consent_basis` |
| `research` | A required merge field is missing or blank | Yes — research the row |
| `send` | Cleared | — |

Two properties worth knowing about, because they are load-bearing:

**No fallbacks.** `render.py` raises on an empty merge field rather than
substituting a default. There is no `{{first_name|there}}`, because "Hi there"
tells the reader exactly what they are reading. Unrenderable rows go to
`needs-research.csv`.

**The footer is not optional.** The CAN-SPAM postal address and opt-out line
are appended by the pipeline, and a campaign missing `postal_address` fails to
load. Copy cannot forget what copy doesn't control.

## Layout

```
campaigns/*.toml    sequences and copy, one file per segment
data/               prospect and suppression CSVs (examples committed)
pipeline/           model · compliance · render · assets · outputs · cli
playbook/           the strategy, in five parts
tests/              48 tests, stdlib unittest
```

Read the playbook in order:

1. [Who to email, and where to find them](playbook/01-icp-and-sourcing.md)
2. [The sequences](playbook/02-sequences.md)
3. [Deliverability](playbook/03-deliverability.md) ← read before sending
4. [Compliance](playbook/04-compliance.md)
5. [Metrics](playbook/05-metrics.md)

## Editing the copy

Copy lives in `campaigns/*.toml`. Edit it — the shipped copy is a starting
point, not a finished asset. Then re-run:

```bash
python3 -m pipeline validate
```

`validate` lints every campaign: merge fields that `required_fields` doesn't
guarantee, subjects too long for a mobile preview, touches sharing a send day.
It catches the failure mode where a template quietly depends on a column your
list doesn't reliably carry.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

The example data in `data/prospects.example.csv` is a fixture with one row per
intended outcome — a suppressed address, a suppressed domain, a role account, a
CASL row, a GDPR row, a row with a missing quote — so the end-to-end tests
assert on exact counts: 14 considered, 7 sendable, 1 research, 3 held, 3
blocked, 27 drafts.
