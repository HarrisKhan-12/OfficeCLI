# 1. Who to email, and where to find them

Cold email fails on targeting far more often than on copy. A mediocre email to
the right person outperforms a brilliant one to the wrong person, every time.
Four segments, ordered by how fast they reply.

The rule that governs all of them: **every row carries a `signal_quote` — a
verbatim thing that person or company published.** No signal, no send. The
pipeline enforces this; `needs-research.csv` is where unresearched rows go to
wait, not a queue to be cleared by lowering the bar.

---

## Segment A — AI agent & dev-tool companies

**Campaign:** `ai-devtools` · **Asset:** 3-slide .pptx · **Touches:** 4

Teams shipping coding agents, AI IDEs, or LLM products whose users ask for a
real Word/Excel/PowerPoint file. They feel this weekly and can install in one
line, so they are the fastest path to a reply and the best segment to learn on.

**Buying trigger.** A public admission that document export is unsolved: a
changelog note, a roadmap item, a "we shipped PDF instead" in a thread.

**Qualify in.** Ships an agent or LLM product · has users who ask for
deliverables · engineering-led buying · 5–500 people.
**Qualify out.** Pure chat products with no artefact output · anything where a
PDF genuinely is the end state.

**Where to source.** Product changelogs and release notes; GitHub repos
depending on `python-pptx` / `openpyxl` / `docx`; YC and Product Hunt launches
in the agent category; conference talks on agent tooling.

**What the signal must be.** Their own words about the export gap. "They build
AI agents" is not a signal — it is a category.

---

## Segment B — Enterprise document-automation teams

**Campaign:** `enterprise-docops` · **Asset:** 2-page .docx brief · **Touches:** 4

Ops, finance, legal and platform engineering teams generating recurring
documents — month-end packs, regulatory filings, contract sets. Longest cycle,
largest deal, and the only segment where you need a commercial answer ready
before you start.

**Buying trigger.** Infrastructure pain, not feature envy: an Office update
that broke a pipeline, a migration off a Windows VM, a containerisation push, a
compliance requirement for reproducible output.

**Qualify in.** Named document/reporting pipeline · Office COM, Apache POI or
similar in the stack · engineering owns it · regulated or high-volume output.
**Qualify out.** No engineering ownership · fewer than ~100 documents a month —
the pain is not yet worth a migration.

**Where to source.** Engineering blogs and conference talks mentioning report
pipelines; job postings naming Office automation, OpenXML or POI; GitHub issues
on enterprise doc libraries.

**Before you send.** Decide what you sell them. Apache 2.0 answers procurement,
but "who supports this in production" will be the second question and you need
an answer that is not silence.

---

## Segment C — Agencies, dev shops & AI consultancies

**Campaign:** `agencies` · **Asset:** 2-page .docx brief · **Touches:** 4

They rebuild document export on engagement after engagement. One win compounds:
an agency that adopts this installs it across their whole client book.

**Buying trigger.** Repetition. Two or more client case studies involving
document generation, reporting or export.

**Qualify in.** Builds custom software or AI automations for clients · 5–200
people · case studies mention reporting, exports or document workflows.
**Qualify out.** Pure design/brand shops · staff-augmentation bodyshops with no
technical point of view.

**Where to source.** Agency case-study pages; Clutch and similar directories
filtered to automation; partner directories of adjacent tools; LinkedIn posts
about client delivery pain.

**The angle that works.** Margin, not features. Export is work clients expect
to pay for and reliably underestimate. If the build cost collapses, the line
item does not have to.

---

## Segment D — Developers with public python-pptx / OpenXML pain

**Campaign:** `oss-maintainers` · **Asset:** 2-page .docx brief · **Touches:** 3

The highest reply rate and the lowest volume in the programme. Every row is
hand-researched, and that is the point — you are answering a question someone
actually asked in public.

**Buying trigger.** They wrote the problem down. A GitHub issue, a Stack
Overflow question, a blog post, a frustrated thread.

**Qualify in.** Published a specific, recent (< 12 months) complaint about a
docx/xlsx/pptx library · the complaint is something OfficeCLI genuinely fixes.
**Qualify out.** Anything you cannot actually solve. Sending this segment a
near-miss burns the one thing you have with them.

**Where to source.** GitHub issue search across `python-pptx`, `openpyxl`,
`python-docx`, `docxtpl`, Apache POI and the OpenXML SDK; Stack Overflow tags;
`site:reddit.com/r/learnpython pptx` and similar.

**Three touches, not four.** This audience reads persistence as spam and will
say so publicly. The sequence is configured for three and should stay there.

**`company` is deliberately not required** for this segment — many are
individuals, and the copy never references an employer.

---

## List hygiene, in the order it matters

1. **Verify every address.** Bounces above ~3% damage domain reputation
   directly. Run the list through a verifier (NeverBounce, ZeroBounce,
   Bouncer); drop anything not "deliverable". This is not optional.
2. **No role accounts.** `info@`, `sales@`, `support@` and friends are blocked
   by the pipeline. `--allow-role-accounts` exists; you should almost never
   want it.
3. **Suppress before you send, not after.** Every "no", every bounce, every
   unsubscribe goes into `data/suppression.csv` the same day. Domain-level
   entries for anyone whose legal team asks.
4. **Dedupe by domain.** Two people at the same company inside one sequence
   reads as a blast. One contact per domain per cycle.
5. **Re-verify anything older than 90 days.** B2B lists rot at roughly 2% a
   month.

## Realistic volumes

| Segment | Sourceable/week | Research cost/row | Expect a reply from |
|---|---|---|---|
| A — AI dev tools | 40–60 | 5 min | 8–15% |
| B — Enterprise | 20–30 | 15 min | 3–6% |
| C — Agencies | 40–60 | 5 min | 5–10% |
| D — OSS devs | 15–25 | 10 min | 15–25% |

Those reply rates assume the research is real. Sending 500 unresearched rows a
week will underperform 50 researched ones and cost you the domain. See
[05-metrics.md](05-metrics.md) for what to do when the numbers come in lower.
