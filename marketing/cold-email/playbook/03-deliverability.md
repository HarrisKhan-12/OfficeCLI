# 3. Deliverability

This is the part that decides whether the campaign works. Copy affects reply
rate; infrastructure decides whether anyone sees the copy at all. Get this
wrong and no amount of good writing recovers it.

## The one rule

**Never send cold email from `officecli.ai` or any domain you rely on.**

Spam complaints attach to the sending domain, and reputation damage is slow to
undo. Buy a separate domain for outreach, accept that it is disposable, and
keep your real domain clean for the mail your users actually want.

    officecli.ai            → product, docs, transactional. Never cold outreach.
    try-officecli.com       → cold email. Redirect the root to the real site.
    get-officecli.com       → second outreach domain, for volume.

## Setup, in order

**1. Domains.** Register 2–3 outreach domains. Redirect each root to
`officecli.ai` so a curious recipient lands somewhere real.

**2. Authentication — all three, before a single send.**

- **SPF** — `v=spf1 include:<your-provider> -all`
- **DKIM** — enable at the provider, publish the key
- **DMARC** — start at `v=DMARC1; p=none; rua=mailto:dmarc@yourdomain`, then
  move to `p=quarantine` once reports are clean

Missing DKIM alone will land you in spam at Google and Microsoft regardless of
everything else here.

**3. Mailboxes.** 2–3 per domain, each a real human name (`robin@`, not
`hello@` — role addresses are blocked on the receiving side too). Google
Workspace or Microsoft 365; avoid bargain SMTP relays with shared IP pools.

**4. Warm up for three full weeks.** Non-negotiable. Use a warmup tool
(Instantly, Smartlead, Warmbox) that exchanges real conversational mail between
seeded inboxes. A brand-new domain sending 50 cold emails on day one is a
spam-folder outcome with certainty, not probability.

## Volume ramp

Per mailbox, after warmup completes:

| Week | Cold sends/day/mailbox | Notes |
|---|---|---|
| 1–3 | 0 | Warmup only |
| 4 | 10 | Watch bounce rate obsessively |
| 5 | 20 | |
| 6 | 30 | |
| 7+ | 40 | Hard ceiling. Do not exceed. |

Three mailboxes at 40/day = 120 sends/day = ~600/week. If you need more,
add mailboxes and domains — never raise the per-mailbox ceiling. Keep warmup
running underneath the cold volume permanently.

## What gets you filtered

**Attachments.** Office documents from unknown senders are a genuine spam
signal — decades of macro-borne malware made them one. This is in direct
tension with the personalized-asset strategy, so handle it deliberately:

- **Cold touch 1: link, don't attach.** Run `build --no-attach`, upload the
  generated `.docx`/`.pptx` and its `.png` preview somewhere stable, and edit
  the one line in the campaign that says "attached" to point at the URL
  instead. You keep the whole proof and pay none of the filter cost.
- **Attach once the thread is warm.** After a reply, an attachment is expected
  and lands fine. The `.eml` drafts the pipeline writes are already built for
  exactly this.
- **If you insist on attaching cold**, do it only from a fully warmed domain,
  only to Segment D (who tolerate it best), and A/B it against link mode on at
  least 200 addresses before rolling it out. Measure reply rate *and* bounce
  rate; a lift in one that costs the other is not a win.

**Links.** One per email, maximum. Never a tracking-pixel domain that is also
your link domain. Bare URLs beat hyperlinked anchor text on cold sends.

**Images and HTML.** Send plain text. The pipeline emits plain text only. HTML
templates with tracking pixels are the single loudest "this is bulk mail"
signal available.

**Open tracking.** Turn it off. It requires an invisible pixel, it inflates
your numbers with false positives from scanners, and Apple Mail Privacy
Protection has made open rate meaningless anyway. Track replies, which are what
you actually care about.

**Volume spikes.** A mailbox that sends 10/day for a month and then 200 in one
afternoon gets flagged. Ramp, always.

**Identical bodies.** Sending the exact same text to hundreds of addresses is
detectable and detected. Genuine per-row personalization — the kind this
pipeline enforces — happens to be the best available defence against bulk
filtering, which is a pleasant alignment of incentives.

## Monitoring

- **Bounce rate** — must stay under 3%. Above 5%, stop and re-verify the list.
- **Spam complaints** — under 0.1%. Above that, pause the domain entirely.
- **Google Postmaster Tools** — set it up for every outreach domain on day one.
- **Seed testing** — keep personal Gmail/Outlook/Yahoo accounts on every
  campaign and check where the mail actually lands, weekly. Inbox placement is
  the only metric here that matters and the only one you have to measure by hand.

## When reputation is already damaged

Stop sending from that domain. Not "slow down" — stop. Let it sit for 30 days,
re-warm for another three weeks, and restart at week-4 volumes. In most cases
buying a fresh domain is cheaper and faster than rehabilitating a burned one,
which is precisely why the outreach domains are kept separate from the real one.
