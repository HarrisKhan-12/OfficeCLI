# 5. Metrics

## Measure replies, not opens

Open tracking needs an invisible pixel, which hurts deliverability, and Apple
Mail Privacy Protection pre-fetches images so a large share of your "opens"
are machines. The number is both harmful to collect and untrue. Don't.

The funnel that matters:

    sent → delivered → replied → positive → call → install → retained

## Benchmarks

For researched B2B cold email at low volume. If you are sending unresearched
lists, none of this applies and you should expect roughly a fifth of it.

| Stage | Poor | Working | Good |
|---|---|---|---|
| Bounce rate | > 5% | 2–3% | < 1% |
| Reply rate (all touches) | < 3% | 5–10% | > 12% |
| Positive reply share | < 20% | 30–40% | > 50% |
| Reply → call | < 20% | 30% | > 40% |
| Spam complaints | > 0.1% | < 0.05% | ~0 |

Per segment, expect roughly: OSS devs 15–25% reply · AI dev tools 8–15% ·
agencies 5–10% · enterprise 3–6%. Enterprise looks worst and may still be worth
the most; judge segments on pipeline value, not reply rate.

## What to record

One row per send cycle. A spreadsheet is fine — the point is that it exists.

| Field | Source |
|---|---|
| `run_id`, `campaign`, `sent` | `manifest.json` |
| `bounced`, `replied`, `positive`, `negative` | your sending platform |
| `calls_booked`, `installs`, `notes` | you |

`manifest.json` already carries the sent side of this with per-row decisions,
so the only manual entry is what happened after.

## Kill criteria

Decide these before you start, when you are not emotionally invested:

- **Bounce rate > 5%** → stop the campaign. Re-verify the entire list before
  any further sending. This is a domain-reputation emergency, not a metric.
- **Spam complaints > 0.1%** → pause the domain entirely. Not the campaign, the
  domain.
- **Reply rate < 2% after 200 sends** → the targeting is wrong. Do not rewrite
  the copy; rebuild the list.
- **Positive replies < 20% of replies after 50 replies** → the copy is
  attracting the wrong conversation. Now rewrite the copy.
- **A segment under 3% after 400 sends** → cut it and move the volume to a
  segment that is working.

The distinction that matters: **a low reply rate is a targeting problem; a bad
reply mix is a copy problem.** Teams reliably get this backwards and spend
three weeks rewriting subject lines for a list that was never going to answer.

## Weekly review

Thirty minutes, same time every week:

1. Bounce and complaint rates — against the kill criteria above, first, before
   anything else.
2. Inbox placement — check the seed accounts by hand. This is the only way to
   know where the mail is landing.
3. Reply mix by segment — where are the good conversations coming from?
4. Read the negative replies. They tell you what the copy is promising that the
   product isn't.
5. Clear `needs-research.csv` — either research the rows or delete them. Do not
   let it become a graveyard.
6. Update `data/suppression.csv` from the week's replies.

## Sample size

Do not draw conclusions from fewer than 200 sends per arm. At 50 sends, a 4%
and an 8% reply rate are the same number with noise on top, and acting on that
difference is how teams talk themselves into rewriting something that worked.

## What good looks like at 90 days

Running two domains, six mailboxes, ~500 researched sends a week across four
segments: expect roughly 30–50 replies a week, 12–20 of them positive, 5–10
calls, and a clear read on which two segments deserve all your volume.

That last part is the actual deliverable of the first 90 days. The campaign's
job at this stage is to tell you where the demand is — the pipeline exists so
that answer arrives cleanly rather than buried in noise.
