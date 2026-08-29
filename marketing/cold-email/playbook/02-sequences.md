# 2. The sequences

All copy lives in `campaigns/*.toml`. This file explains the reasoning, so that
when you edit the copy — and you should — you don't accidentally remove the
part that was working.

## The rules the copy follows

**One observation, one claim, one ask.** Every touch does exactly three things:
proves you looked at them, says one true thing about the product, asks one
question. Anything else gets cut.

**Under 120 words.** Touch 1 in every sequence is 70–110 words. Cold email is
read on a phone in a notification preview; length is read as "this is a
broadcast" before a word is processed.

**No fallbacks, structurally.** `render.py` refuses to substitute an empty
field. There is no `{{first_name|there}}` because "Hi there" tells the reader
exactly what this is. A row that can't be personalised doesn't get sent.

**The ask is interest, not calendar.** Touch 1 never asks for a meeting. "Worth
ten minutes with whoever owns export?" gets a reply from someone who isn't
ready to book; a Calendly link gets silence from the same person.

**Name the limits.** `agencies/t3` is literally a list of things OfficeCLI
won't do; `enterprise-docops/t3` includes the escape hatch. Stating limits is
the single most reliable trust move available in a cold email, and it filters
out the people who would have churned anyway.

**Ban list.** "I hope this finds you well" · "Quick question" · "Just circling
back" · "I wanted to reach out" · "synergy", "leverage", "solution" ·
exclamation marks · any compliment you didn't earn by reading their work.

## Sequence shapes

| Campaign | Touches | Days | Shape |
|---|---|---|---|
| `ai-devtools` | 4 | 0, 3, 8, 14 | signal → the render loop → breadth → close |
| `enterprise-docops` | 4 | 0, 4, 10, 18 | infra pain → reframe as a question → due diligence → close |
| `agencies` | 4 | 0, 4, 9, 15 | repetition → margin → limits → close |
| `oss-maintainers` | 3 | 0, 5, 12 | their issue → offer to solve it → close |

Enterprise runs on a longer gap because the reader is in meetings; OSS runs
short and stops early.

**Touch 2 replies into touch 1's thread** — the subject is prefixed `re:`. Same
thread means the reader sees the original underneath, which is why touch 2 can
be shorter than touch 1 and still make sense.

**The breakup touch is not a guilt trip.** It states the file is closed and
leaves a link. A meaningful share of replies to any sequence come from this
one, because it is the only touch that costs the reader nothing to answer.

## The attachment is the argument

Every sequence's first touch references a document that OfficeCLI generated for
that specific prospect — their quote inside it, the reproduction commands on
page 2. It's the demo, and it is the only claim in the email the reader can
verify without leaving their inbox.

**But read [03-deliverability.md](03-deliverability.md) before attaching
anything to a cold send.** Office attachments from unknown senders are a real
spam signal. `--no-attach` builds the asset and leaves it off the draft; the
recommended cold-start posture is to link the asset rather than attach it, and
attach only once the thread is warm.

## Subject lines

Lowercase, short, specific, no hook. They should look like a subject line a
colleague would write, because that is the only thing that survives a phone
preview.

Shipped: `{{company}} + .pptx export` · `{{current_stack}} in CI` · `the export
ticket, every project` · `your {{current_stack}} question` · `the boring parts`
· `what it won't do` · `closing the file`

Spares to test: `your {{signal_reference}}` · `python-pptx, but with eyes` ·
`the render loop` · `one binary, three formats` · `wrong person?`

Never: anything with `Re:` faked on touch 1 · `{{first_name}}, quick question`
· emoji · `[Case study]` · anything promising a percentage.

## What to A/B, in order

Test one thing at a time, minimum 200 sends per arm, and give it a week before
you read the result.

1. **Subject line.** Biggest lever on open rate, cheapest to change.
2. **Asset delivery** — link vs attach. Affects deliverability *and* reply
   rate, in opposite directions. Measure both.
3. **Touch-1 CTA** — interest question vs "want the snippet?".
4. **Sequence length** — 3 vs 4 touches per segment.
5. **Send day.** Tuesday–Thursday beats Monday and Friday, but check your own
   data before believing that.

Do not test copy variants until targeting is settled. A 2% reply rate caused by
a bad list will not be fixed by a better subject line.
