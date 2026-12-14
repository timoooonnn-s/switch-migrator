# Anonymising captures — how output leaves the building

**Audience:** whoever runs `anonymize` at work, and whoever maintains it.

The tool's parsers are tested against real switch output, and real switch
output names the company's switches, servers, addresses and secrets. This one
command is what stands between those two facts. Everything the capture requests
in [CAPTURE-REQUESTS.md](CAPTURE-REQUESTS.md) ask for goes through it.

It connects to nothing, needs no config and no credentials.

```bash
switch-migrator anonymize output/raw raw-anon \
    --key-file ~/anon.key --replace <company> --replace <site-code>

switch-migrator anonymize running-config.txt rc-anon.txt   # one file works too
```

Menu: `a`. The menu asks for the same two things the flags take.

---

## 1. The one rule everything else follows from

**A replaced character is never the one it replaced.** Every letter, digit,
IPv4 octet and MAC hex digit is drawn from its alphabet minus the original. It
sounds like a detail and it is the difference between a copy and a leak: a port
named `to-core-01` and the switch `core-01` are both learned names, the longer
one is substituted as a unit, `core` is a role word that stays - and when the
two digits happened to land on themselves, about one key in a hundred, the
output still read `mz-core-01`. The read-back check found it; the rule is what
stops it.

**Every replaced value keeps its length and its shape.** Several tables in
VOSS and ERS output are read by column position, so a substitute one character
shorter shifts every column after it and the capture stops testing what it was
taken to test. A thirteen-character switch name becomes a different
thirteen-character name; a three-digit octet becomes a different three-digit
octet; `ü` becomes an ASCII letter, one character for one.

The cost is that the *shape* of a name survives: `D200100123456_16` comes out
as something like `D523778842880_16`. That is the trade, taken on purpose.

The same input always gives the same output within one run, so an LLDP
neighbour still matches the other switch's own sysname, and a name a table cut
short still matches the full one (the mapping is prefix-preserving).

---

## 2. What is replaced, and what is kept

| Replaced | How |
|---|---|
| switch, server, port, VLAN and I-SID names; serials; the domain; the login in a path | each character becomes another of its class; separators, case and the role words stay |
| IPv4 | octet by octet, same number of digits, prefix-preserving — hosts of one subnet stay in one subnet. Never lands in loopback, multicast or reserved space |
| IPv6 | group by group, same widths, same `::`. A `fe80`/`ff02` first group stays: that says what KIND of address it is, not whose |
| MAC addresses | the vendor part (OUI) is kept, the host half replaced. Includes the IS-IS system id form `0c03.5436.0084.00`, whose trailing selector byte stays |
| mail addresses | masked (`xxx@xxxx.xx`) — a mail address names a person and no parser reads it |
| sys-location, sys-contact | masked |
| an LLDP neighbour's `PortDesc` / `PortDescr` | masked **whole** — free text written on a device we do not own; on a managed CPE it is a service record naming a third party |
| keys, passwords, communities, SNMP users | masked with `x` |

| Kept, on purpose | Why |
|---|---|
| port numbers, VLAN ids, I-SIDs, MLT ids, c-vids | the structure every parser and every plan is built on |
| models, releases, part numbers | `VSP-7254XSQ`, `9.4.0.0`, `DSGDPM624` — the same on every unit |
| role words: `ist`, `vist`, `smlt`, `core`, `dvr`, `agg`, `uplink`, `spine`, `leaf`, `quarantine` | the tool's own rules read them: an MLT is the IST by its name, a port is an uplink by its neighbour matching `core-*` |
| `0.0.0.0`, `127.0.0.1`, `224.0.0.5`, netmasks, the all-zero IPv6 | they name no host, and a substitute would be a lie the reader has to see through. `0:0:0:0:0:0:0:0` is how LLDP says a neighbour has no IPv6 address at all |
| vendor defaults and names built from numbers | `Default`, `ISID-2500695`, `BVLAN-1`, `MLT002` |
| bare CLI words | `end`, `exit`, `show`, `static`, ... — rewriting a keyword damages the capture without hiding anything |

A dotted quad is decided **once for the whole run**: seen in a version's place
anywhere (`software version : 9.4.0.0`, `Build 9.4.0.0`, `SW:v7.6.9.012`), it
is a version everywhere. Before that, `9.4.0.0` was kept under its label in one
file and rewritten as an address in a sentence in the next — one value with two
answers. The review list names every value decided that way.

**A version's place is the WORD in front of it, and brackets are not that
word** (2026-12-14, D49). `(9.4.0.0)` used to count on its own, because that is
how a sysDescr prints a release. A session log's own header line is
`# session log: <host> (10.125.36.220) as <login>`, so the switch's management
address counted too — and, by the rule above, one such line kept it in clear in
every file of the run, filed under "kept as software versions" where a reader
scanning for leaks has no reason to stop. A release printed in brackets is still
kept: a capture that prints one prints it after `Build` or `software version :`
somewhere as well, and the run-wide set carries that everywhere. The cost is
that a capture printing its release in brackets and nowhere else now has it
rewritten as an address — a cosmetic wrong in a copy, against an address that
leaves the building.

---

## 2a. The field that is masked whole, and what that costs

An LLDP neighbour's **`PortDesc`** (VOSS spells it `PortDescr`) is free text
written on a device we do not own. On a managed CPE it is a service record:

    PortDesc:  IfType[Customer:Branch] Customer[<a real company>]
               SID[CPE1410…] Site[ZRH6] Comment[…] IfStatus[Monitored]

That is a **third party's** name, service id and site code. Until 2026-12-14 it
came through untouched and was **not on the review list at all** — every
structured field of the same block (`SysName`, `ChassisId`, the addresses) was
substituted correctly, which is exactly what hid it: the read-back looks for the
values that were *learned*, and free text under a label is never learned (D49).

It is masked whole now, on the engineer's decision. **The cost is real and was
taken knowingly:** the same field on a switch-to-switch link reads
`Extreme Networks 5520-24T-FabricEngine - 1000BaseTX Port 1/1`, and the model
and the far-end port go with it. Nothing in either tool reads
`port_description`, so nothing breaks today; a future parser of it would have to
ask for a capture taken with `--replace` instead. The mask keeps the length and
the word spacing, so a fixed-width table still cuts the same way.

Two smaller gaps stay, both covered by `--replace`: a session log's header names
the **login** (`as gd260,`) outside any path, and an FQDN's **domain** survives
when no `ip domain-name` line taught it.

## 2b. The login banner: which one, and why it matters

Two different things are called the banner and only one of them is handled.

**In a running-config it is masked whole**, both spellings — `banner motd "..."`
on VOSS, `banner <n> "..."` on ERS/BOSS — because `banner` is one of the
keywords in `_SECRET_LINE`. The two production captures carry 20 such lines
between them and every value in them is `x`. The bare keywords `banner custom`
and `banner displaymotd` stay, and carry nothing.

**Printed at login, in a session log, it is not.** There is no keyword in front
of it — it is prose between two rules of asterisks — so nothing substitutes it,
and nothing reports it either. That second half is the one to know about: the
review list scans for identity-*shaped* text, and a sentence has no shape. Shown
against a synthetic banner, what the review list says is:

    [place] 'Site contact'                              session.log:3
    [label] 'site: Jane Roe, +41 44 000 00 00'          session.log:3

...and nothing at all about `Property of <a real company> - unauthorised access
prohibited` on the line above. A colon is what gets a line listed. So the
sentence that names the customer is exactly the line the review list is blind
to, and until 2026-12-14 this document and the module docstring both claimed the
opposite.

**For a printed banner, use `--replace`,** deliberately, before the capture
leaves. Nothing detects it for you.

This is latent rather than live: **no capture in this repository is a session
log**, so no run has met one, and every real banner held here came from a
running-config and is masked. Widening the review list to report the prose above
a session log's first prompt is the fix, and it waits on one real session log —
guessing at the fence around a banner either leaks or mangles a capture.

## 3. Three things that make it checkable

### Everything goes through it

The file's suffix is never asked. A file is read as text if it **is** text —
`.txt`, `.cfg`, a `.json` snapshot, notes someone saved as `.md`, a file with
no suffix at all. A file that is **not** text is **not copied**: it is named in
the summary and left behind.

This was the hole that mattered most. A suffix allow-list used to decide, and
everything else was copied verbatim into the folder that leaves the building.
Seven of this repository's own lab transcripts went through that branch with 19
addresses, 29 MAC addresses and 3 mail addresses intact; an `.xlsx` migration
plan — every real name in the window — would have gone the same way.

File and folder **names** are anonymised too. `fe-01_show_running_config.txt`
is how a capture saved by hand is named, and `_` used to count as part of the
word, so the folder got renamed and the file inside it did not.

### The copy is read back

Every value that was replaced is looked for **where it came from**: the same
value, on the same line, unchanged. A survivor is a leak — reported with its
file and line, and the run exits non-zero:

```
DO NOT SEND <folder> YET: 1 occurrence(s) of a value that was replaced
elsewhere came through here. They are at the top of the review list.
```

That is a bug in the patterns, not a judgement call: the value was recognised,
it was substituted somewhere, and it is still standing somewhere else. Send the
review list's leak section rather than the folder, and it gets fixed.

Position is what makes the check mean anything. Asking only "is this value
anywhere in the output" also finds the case where a random substitute happens
to spell some *other* real value, and then says `DO NOT SEND` about a folder
that is fine. The key is random unless `--key-file` is given, so that is not a
theoretical worry: it fired on roughly one run in three of the ERS capture set.
A signal that cries wolf is worse than no signal, because it is the signal that
is supposed to stop a folder going out.

### What it did not recognise is written down

`<target>-review.txt`, **beside** the folder — never inside it. The folder is
what leaves; the list stays, because it quotes the real capture.

It names every token that came through unchanged and looks like it names
something. On a production capture set that is under ten lines, which is a
review a person can actually perform. "Best effort, skim the result before
sending it" never was, over four thousand lines of running-config.

---

## 4. Reading the review list

| Section | What it means | What to do |
|---|---|---|
| `not text - NOT copied` | the file never went through the anonymiser and is not in the copy | look at it yourself, and add it by hand only if you have read it |
| `LEAK` | a value replaced elsewhere is still standing here | do not send the folder; this is ours to fix |
| `kept as software versions` | dotted quads treated as versions for the whole run | glance at it: an address wrongly listed here would have been kept |
| `masked` | free text that was masked in one place and reads the same somewhere else | usually an ordinary word (`site`, `contact`); judge it |
| `ipv6`, `email`, `url`, `domain` | identity-shaped and left alone | should be empty or vendor-only; anything of yours goes in `--replace` |
| `label` | a `label: value` line still holding its value — `CardSerial#`, `Owner`, `Room` | `--replace` the value, or edit the copy |
| `place` | where a thing physically is, as prose: `Rack B12`, `hall 4`, `DC2` | nothing replaces a sentence; decide whether it may go |
| `quoted` | quoted free text, short enough to be a name somebody typed | usually a keyword; `--replace` what is not |

---

## 5. The two flags, and why they exist

### `--replace WORD`, `--replace-file FILE`

Nothing in a capture says that `AZ4` is a site code or that `Fabrikam` is a
customer. The person running the command is the only one who knows, so their
words skip the length and keyword guards entirely. Repeatable; the file form
takes one word per line and ignores `#` comments.

This is also the answer to everything in the review list that the patterns
cannot decide.

### `--key-file FILE`

One mapping key, reused. **Without it every run picks a random key**, so the
configs sent one week and the show output sent the next put the same switch
under two different names and the two folders cannot be matched to each other
at all.

The file maps the copy **back** to the real names. It is as sensitive as the
captures themselves: it stays on the work machine, and it is created readable
only by its owner (`0600`).

---

## 6. What it cannot do

A banner that names a customer in a sentence is a sentence, and no pattern here
will know. Free prose — a note, a motd, a `[REVIEW]` comment someone typed — is
best effort. The `place` and `quoted` sections of the review list are what make
that visible, and `--replace` is how it gets answered.

A name is also only replaced if something **learned** it, and the read-back
looks for the values that were replaced — so a name no learner reads is a name
the leak check never looks for (D45). Four of the five leaks that found came
out under a review list that reported nothing. The learners are listed in
`_NAME_COLUMNS`, `_NAME_LINES`, `_NAME_LIST_LINES` and `_JSON_NAME_KEYS`, and
anything this tool writes itself belongs in one of them, because we own the
shape.

It is also not a classifier. An LLDP SysDescr like `HPE ProLiant DL380 Gen10`
is kept, because on switch gear that field is a hardware string — but on a
server it can be whatever the admin put there, and nothing here can tell the
two apart. If your servers advertise something you would not send, say so and
it becomes a pattern rather than a judgement call.

---

## 7. A run, start to finish

```
13 file(s) anonymised into .../anon
  51 name(s), 8 address(es), 1 MAC address(es), 3 masked value(s)
  NOT copied, not text (1): plan.xlsx
  review list: .../anon-review.txt (19 unchanged value(s) worth a look)
  the review list quotes the real capture - it stays, the folder goes
```

and the list itself:

```
## kept as software versions, not addresses
  8.10.9.0

## not text - NOT copied, look at these yourself
  plan.xlsx

## masked - 1 distinct, 1 occurrence(s)
  contact    [hh-95-d82-d0/hh-95-d82-d0_show_running_config.txt:28]

## place - 2 distinct, 2 occurrence(s)
  Rack B12    [notes.md:1]
  hall 4      [notes.md:1]

## quoted - 2 distinct, 2 occurrence(s)
  BVLAN-1    [hh-95-d82-d0/hh-95-d82-d0_show_running_config.txt:50]
  BVLAN-2    [hh-95-d82-d0/hh-95-d82-d0_show_running_config.txt:51]
```

Eight lines to read. One of them — `Rack B12, hall 4` in a note — is a real
decision; the rest are a vendor keyword, a label word and a file the tool
refused to copy.

---

## 8. For whoever maintains it

| Where | What |
|---|---|
| `switch_migrator/identifiers.py` | the vocabulary: what *looks like* an identity. One finder per kind in `_FINDERS`, plus `looks_like_ipv6`, `domains`, `labelled_value`. Also the review list itself (`scan`, `render`) |
| `switch_migrator/anonymize.py` | the substitution: `Anonymizer.learn_from` (pass 1), `.rewrite` (pass 2), `.leaks` / `.survived` (pass 3), and the tree/file entry points |
| `tests/test_identifiers.py` | what counts as identity-shaped, and what the list says |
| `tests/test_anonymize.py` | the guarantees, one test each |
| `council/DECISIONS.md` **D28** | why it was rebuilt, and what was found wrong |

`identifiers.py` is the lower layer on purpose: the replacer and the reviewer
use the **same** regexes, so a pattern cannot drift between "what we replace"
and "what we check for". `anonymize.py` imports `identifiers`, never the
reverse.

Adding a kind of identity is a line in `_FINDERS`, a line in `KINDS`, and —
when it should be replaced rather than reported — a substitute method and a
call in `rewrite`.

### How a change is proved

Four things, run over this repository's eleven capture sets:

1. **Widths hold.** Every line of every file has the same length after as
   before. Pinned by `test_every_line_keeps_its_length`.
2. **It still parses the same.** Four sets — including the production one — are
   collected before and after and compared on ports, VLANs, MLTs, uplinks,
   bindings, usage, MACs and media: identical on all eight.
   `test_an_anonymised_capture_reads_like_the_original`.
3. **Nothing is carried across.** Files anonymised plus files named equals
   files in the source. `test_every_file_is_either_anonymised_or_named`.
4. **The leak signal does not cry wolf.** 132 runs with random keys over all
   eleven sets reported nothing.

5. **Nothing this tool WRITES keeps a device name.** One offline run with
   every output flag on — configs, extracts, worksheets, CSVs, a commands
   file, a manifest, a snapshot, a handover bundle — anonymised whole, and any
   name left in a file or in a file name fails with the line.
   `test_nothing_this_tool_writes_keeps_a_device_name`. This is the sweep that
   found four of D45's five leaks: the first four checks above all run over the
   capture sets, the files the tool *reads*.

### JSON, and the config inside it

A JSON file (`--save-snapshot`, a MAC snapshot, a manifest) is learned from by
**key**, not by line: JSON says what a name is with `"sysname": "..."`, which
no line pattern sees. The keys that hold this tool's own labels are excluded —
`sources[].name` is `sys-info`, not a device — and the review list skips its
quoted-free-text detector inside JSON, where every key and value is quoted and
it otherwise reported 489 findings for one snapshot.

A snapshot taken with `--extract-config` also keeps a **whole running-config**
as one JSON string, where the newlines are `\n` escapes — so every
line-anchored pattern here saw one enormous line and matched nothing in it
(D45: the copy came out with `snmp-server name`, `prompt`, location, contact
and two RADIUS keys in clear, while the addresses in it *were* replaced,
because the address passes are the only ones that do not care where a line
starts). Such a string is lifted out of the file, learned from and rewritten as
the text it is, then encoded and put back — apart from the file around it, so
its addresses are not rewritten twice and still match the same addresses in the
`show lldp` capture beside it.
