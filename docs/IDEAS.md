# Ideas

Things that might be worth building, where **nobody has decided whether we want
them**. That is the whole difference from the two neighbouring lists:

* [FOLLOW-UPS.md](FOLLOW-UPS.md) — decided, designed, **waiting on something**
  (a capture, an answer, a device). It will be built when the thing arrives.
* [CAPTURE-REQUESTS.md](CAPTURE-REQUESTS.md) — the device output that is the
  thing being waited on.
* **this file** — not decided. An idea here may be built, may be dropped, may
  sit for a year. Nothing here is a commitment, and an idea that turns out to
  be wanted moves to FOLLOW-UPS or straight into the code.

An idea is written down with what it would cost and what it would displace, not
just what it would give, because on a one-page sheet everything is a trade.

---

## I1. The patch cable number on the Cabling tab

**Raised 2026-12-03 by the engineer**, after the AixBOMS importer started
reading the numbers: *"Keep the patch cable number as an idea for the cabling
list. Maybe it makes sense to put it on there but I'd need to think that really
out."*

**What it would give.** The patch cable number is the only identifier a person
at a patch panel can read off the cable in their hand. Every other column names
something at one end or the other - a switch, a port, a device - and the cable
itself is what they are actually holding. The importer already reads both
numbers per link (`Von Port Patchkabel` and `End Port Patchkabel`), so the data
costs nothing: today it goes to `aixboms-<stamp>.txt` and nowhere else.

**What it would cost.** The Cabling tab is A4 landscape at 100 %, and its ten
columns add up to exactly the page width (`report/migration.py:PRINT_WIDTHS`,
D21/D22). A cable-number column is about 8 characters, so adding one means
taking roughly that much off something else. The candidates, worst first:

* `End device` (30) — the widest, and the one an installer reads to know what
  they are moving. Shrinking it wraps names onto a third line.
* `Notes` (30) — the tool writes real sentences into it ("not moving: looks
  unused - check nothing is plugged in"). Shrinking it buries them.
* `Old switch` / `NEW switch` (16 each) — the only ones with slack, if switch
  names are short at this site. They are not short in the inventory seen so
  far.

So this is not "add a column", it is "which of three things matters less than
the cable number", and that is the engineer's call, not the tool's.

**Open questions if it is wanted.**

* **One number or two?** Each link has a number at our end and one at the far
  end. Two columns is 16 characters; one column showing our end only is 8 and
  loses the far end.
* **What goes in the cell when there is no export?** Most runs will not have
  one, and a column that is blank for every link on most sheets is worse than
  no column - it is a column the installer learns to ignore.
* **Would the Engineering tab do?** It already carries the AixBOMS status and
  has no page-width limit. If the number is for whoever plans rather than
  whoever patches, it belongs there and the trade above disappears.

**Smaller version that costs nothing:** put the number in the existing `Notes`
cell of the rows that have one ("cable 300903"). No layout change, no blank
column on export-less runs, and it is on the paper. It is less findable than a
column of its own - you cannot scan down it - which may well be the reason to
reject it.

---

## I2. Carrying a hand-made change back into the next plan

**Raised in round 6**, and parked there rather than here; recorded so the two
lists do not disagree. A parameter changed by hand during a window is not fed
back into the plan for the next one: `--check-config` sees it afterwards as
EXTRA, "something on the switch the file didn't ask for", with no way to say
"and it should be in the file next time". See the end of
[../council/OPEN-QUESTIONS.md](../council/OPEN-QUESTIONS.md). Nobody has asked
for it.

**Sharper than that, found 2026-12-04** while writing up R9: a hand-made change
at the **global** level is not even EXTRA - it is invisible. `config_check`
reports EXTRA only for a non-global context the file configures, because the
global level "holds far more than this file" and is deliberately exempt
(`config_check.check`, the `if context:` guard). So a global line nobody asked
for - a `vlan create`, a `vlan members add`, anything outside an `interface` or
`i-sid` block - is neither MISSING nor EXTRA on the next check.

That is correct for the rule as written: the alternative is reporting every
global default the switch prints, which would bury the real findings. It does
mean this idea is two ideas, and the cheaper one may be the better buy:

* **the whole thing** - carry a hand-made change into the next plan *by
  itself*. Needs a decision about what a "parameter changed by hand" even is,
  and somewhere to record intent. **Still an idea; nobody has asked for it** -
  and since 2026-12-06 the manual bridge exists (`--check-config --adopt`,
  D44), which writes the divergence out as a worksheet for a person to fold
  into config.yaml. Three features now sit on this gap and none closes it: the
  check sees it, D42 made the global half visible, D44 writes both down. The
  next step is the tool *deciding*, which is a different kind of thing - and
  worth building only once somebody has read a few of those worksheets and can
  say which lines they always carry forward.
* ~~**just see it**~~ - **built 2026-12-05** (D42). `--check-config` now
  compares the global level for three command families - `vlan create`,
  `vlan members`, `vlan i-sid` - and nothing else, with the site's own
  `excluded_vlans` as the exemption so ZTP's onboarding VLAN and the B-VLANs
  stay quiet. On the 9.4 lab node that is the difference between three findings
  and eight: it reports the platform VLAN somebody created (`vlan create 40`,
  its member port and its I-SID) and says nothing about the rest.

The half that was built does not make the other half smaller: seeing a
hand-made change is not carrying it forward, and the note says so in as many
words - *"on the switch and nobody asked for it - configured by hand, and not
in the next plan unless somebody puts it there"*. Which is the honest state of
it: the tool now points at the gap it cannot close by itself.
