# One migration, start to finish

The order a DC migration runs in, with the command (and the menu key) for each
step and what to do when a step says no. Every step only reads from the
switches; the one thing that changes a switch is the paste in step 3, done by a
person.

**Two phases, and the line between them is the point.** Everything that can be
ready before the window is **prep**: the plan, the sheet, the new switch's
whole configuration, and the check that the configuration fits. The window
itself is cables and `shut` / `no shut` - and, when something does not come up,
troubleshooting and perhaps a parameter changed by hand. A window spent pasting
configuration is a window spent on work that could have been done on a Tuesday
afternoon.

Lost the thread - who ran what, how far the re-patching got? `switch-migrator
status` (menu `w`) reads the output folder and says which of the steps below it
already holds and what is left. It contacts nothing, so it is safe at any point
in the window, including while a collection is running.

Names below: old switches in `old.yaml`, new pair `leaf-a,leaf-b`, 52-port
model with 4 fabric uplinks. Put the layout in `config.yaml`
(`plan: {ports: 52, uplinks: 4}`) and the flags `--new-ports/--new-uplinks`
can be left out.

---

# Prep — days before the window

Nothing here needs the window. Steps 1-4 can run on any afternoon, and the
more of them that are finished, the shorter the window is.

## 1. Collect, plan, baseline

```bash
switch-migrator -i old.yaml --plan --new-switch leaf-a,leaf-b \
    --save-snapshot --mac-snapshot output/mac-pre
```

Menu: `2` (collect, with running-config and MACs, and the MAC snapshot), then
`5` with a plan.

You get the workbook (**Cabling** with the plan pre-filled - the installer's
tab - and **Engineering**, the same rows with everything needed to configure
them, then Plan, Plan notes, Coverage),
`config/new/leaf-a.cfg` and `leaf-b.cfg`, a snapshot of the old switches, and
the MAC baseline. The installer writes on Cabling only; Engineering shows what
they wrote, row for row by Port ID.

**Read before the sheet goes out:**
* **Coverage**: a switch with thin VLAN data has a sheet with holes in it.
* **Plan notes**: every `check` line is a link a person should look at, such
  as an SMLT leg whose partner was not found, or a teamed server.
* **Plan**: the modules each new switch's ports need - pack them.
* **Shaded rows on Cabling**: unused ports stay on the sheet. Someone has to
  confirm at the rack that nothing is plugged in.
* **The header of each `.cfg`**: PROBLEMS and DECISIONS NEEDED (I-SIDs,
  recorded under `isid_conventions.explicit`, then plan again). There are no
  `[UNVERIFIED]` lines any more - since 2026-12-03 every line the generator
  writes has been seen on a production switch or pasted in the lab.

**A new switch that is already in service** - devices on it already, rather
than fresh from ZTP - gets `--read-new-switch`. It reads the switches named by
`--new-switch` and keeps the plan off the ports that already have something on
them, so the sheet never sends an installer to a port with a cable in it. It is
read-only and optional: without it, and for any switch that cannot be reached,
the plan runs exactly as it does today and the Plan notes say which switch it
could not read.

Changed a NEW switch/port in the sheet? Plan again around it, from the
snapshot, with no device contacted:

```bash
switch-migrator --from-snapshot output/snapshot-<stamp>.json --plan \
    --new-switch leaf-a,leaf-b --pins edited-cabling.xlsx
```

## 2. New switches racked (after ZTP): does the config fit?

```bash
switch-migrator --preflight            # menu: k, then b
```

It reads the switches the `.cfg` files are named after and checks each file
against its switch. **ERROR** means don't paste:
* the port doesn't exist on this switch: wrong model or wrong switch;
* the port runs IS-IS, or belongs to an MLT the file doesn't create: that's a
  fabric uplink;
* an MLT id is already taken by other members;
* LACP is off globally while the file has LACP MLTs. A generated file sets
  `lacp enable` itself, so this one only fires on a hand-written file.

## 3. Paste the new switch's configuration — and check it

**This is prep, not window work.** The new switch is configured, checked and
left ready days before; nothing below needs the old switches to be touched, and
a device plugged into a new port that is already configured simply comes up.

Paste `config/new/<switch>.cfg` on each new switch (`enable`, `configure
terminal`, paste, `end`). The file contains no line that asks a y/n question.

**Turn on your terminal's session log first.** The switch answers each line as
it is typed and that answer is the most precise thing you will ever get about
this paste - afterwards it can only be inferred. The log costs nothing and
makes the next command possible.

```bash
switch-migrator --check-config         # menu: k, then a
switch-migrator check-paste paste.log config/new/<switch>.cfg
```

**MISSING** is a line the switch refused, or that was never pasted. Paste it
by hand and check again. **EXTRA** is something on the switch the file didn't
ask for: a leftover or a default. Take a look; it isn't an error - unless it
says `(global)`, which is a platform VLAN somebody created by hand and no plan
knows about.

`check-paste` reads the session log and quotes what the switch refused, in its
own words, plus any statement of the file that **never echoed at all** - the
case `--check-config` cannot see, because a line that never ran leaves nothing
behind to find. Run both: one reads the switch, the other reads what the
switch said.

**After a window where you changed something by hand**, add `--adopt` to the
check: it writes what each switch has that its file does not to
`config/adopted/<switch>.adopted.txt`, with the lines that belong in
config.yaml separated from the ones only you can decide about. The next plan
starts from the file, so a change nobody folds back is a change that comes
undone (D44).

## 4. Print the Cabling tab

Print the **Cabling** tab: A4 landscape, one page per old switch, ports in
faceplate order, with the new switch and port, Done and Notes. It is the same
tab the installer writes on, so what comes back from the floor is the file.

# The window

Cables, `shut` / `no shut`, and the checks that say whether what moved came
back. If a link does not come up, this is where a parameter gets changed by
hand - and a parameter changed here belongs in the plan afterwards, so the
next window's prep carries it.

## 5. Window opens: what changed, what is already broken?

```bash
switch-migrator -i old.yaml --migration-sheets \
    --changes-since output/snapshot-<plan stamp>.json --health-check
```

Menu: `2`, then `d` and `h`.

* **Changes Since Plan**: a port that came up is a device the plan doesn't
  know about. A port that went down, or another neighbour or device, means a
  planned link may be wrong. Re-plan with `--pins` (step 1) if it matters.
* **Health**: **BLOCK** means stop. Typical causes: a degraded MLT (the first
  cable you pull is an outage), a split vIST, lost uplink redundancy, or VLANs
  with nowhere to land in the fabric.

## 6. Re-patch, tick Done, verify

Technicians move the cables and tick **Done** in the cabling sheet.

```bash
switch-migrator verify cabling.xlsx --verify-watch \
    --mac-baseline output/mac-pre --mac-watch --handover
```

Menu: `v`, with the baseline and the watch offered.

* **PASS**: link up, and a MAC the old port learned is back on this port (or
  the LLDP neighbour matches).
* **WARN**: link up, but not confirmed yet. Quiet hosts haven't spoken.
  `--verify-watch` keeps verifying until every link passes or the number not
  passing stops falling, so you don't retype the command every few minutes;
  `--mac-watch` does the same for the MAC comparison.
* **FAIL**: link down, port missing, or the switch can't be read. A failure
  does not heal by itself - the watch settles rather than waiting on it, and
  the list it leaves you is where to walk.
* **PENDING**: not ticked Done yet.

Both watches are optional and both stop on Ctrl-C without ending the run. With
both given they run one after the other, verification first.

The summary sheet also lists ports that are up on a new switch but in no sheet
row: a cable somebody moved without writing it down.

## 7. Hand over

`--handover` on the verification run (step 6) bundles what that run wrote. The
menu's `b` bundles **everything in the output folder** - the plan, the
checks, the verification - which is usually what the change record wants. One
folder, with an `index.html` that says what every file is.

---

## When you need help from outside the window

Send output, not screenshots, and anonymise it first:

```bash
switch-migrator anonymize output/raw raw-anon    # menu: a
```

Column widths are kept, so the tool reads the copy like the original.
