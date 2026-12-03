# AixBOMS export — captured

**Captured**, not doc-derived: `vsp-8404-export.csv` is the real AixBOMS export
of the production VSP-8404 the next migration moves, as the field engineer
clicked it out of the tool on 2026-12-03 (capture C3). Anonymised by the
engineer before it was sent: hostnames and rack positions are substitutes, the
structure and the patch cable numbers are the tool's own.

It is the only evidence this importer has, and it is why `switch_migrator/aixboms.py`
classifies values by shape instead of by column. What it shows:

* **170 rows for 16 links.** The export repeats the whole tree from each level
  (chassis, slot, port), and a fibre link is two strands (RX and TX) with a row
  each - so each link arrives **six** times. 72 further rows are the containment
  tree (chassis holds slot holds port) and 2 are chassis-level cables (the
  console `DSUB` and the OOB `MGMT` port), which are real links on no port that
  migrates.
* **Our port** is the deepest non-empty `Von Kind*`/`Id` value, and the column
  it sits in changes with the level. `vsp-8404s01x10` is port 1/10.
* **The far end's rack** is in `End Elternidentität` when the end is a device
  and in `End Elternidentität3` when it is a port inside a slot inside a
  chassis - so it has no column of its own and is found by shape
  (`<rack>.u<position>`).
* **Our own rack** (`zx-31.ua12`) is only in the containment rows' parent chain.
  It is the sheet's `Rack (old)` column, which no switch can be asked.
* **`End Port`** is written six ways in one file (`TX3b`, `RX11b`, `CU15`,
  `e3aRX`, `SLOT`, `09`). It is not a port number and is carried as text.
* **It disagrees with the switch in both directions** - the matched
  running-config is the one in `docs/CAPTURE-REQUESTS.md` C4. Six of the
  switch's eighteen live LACP ports have no row here (1/4, 1/8, 1/18, 2/2, 2/4,
  2/7), and four ports here are not LACP servers on the switch (1/23 and 2/23,
  the members of the static MLT 1, plus 2/6 and 2/24). That is what `reconcile`
  exists for.

No `.xlsx` export exists yet: the engineer sent CSV on purpose ("the content per
se is the same"). `_xlsx_rows` is therefore written against openpyxl and the
same column logic, and tested on a workbook this suite writes itself - not on a
real AixBOMS one. When an .xlsx export arrives, add it here and point
`test_aixboms.py` at it.

One thing this export cannot express: the fixture switch's channelised port
`2/1/1`. `s<NN>x<PP>` has room for a slot and a port and no third level, so a
breakout port reconciles as SWITCH ONLY until an export shows how AixBOMS
spells one. That is deliberate - a visible finding, rather than a quiet match
to `2/1`.
