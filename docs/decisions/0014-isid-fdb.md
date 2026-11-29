# 0014 MACs on flex-UNI ports: read from the I-SID FDB, matched by I-SID

**Status:** accepted, 2026-11-29. Extends 0005 (what counts as "in the right VLAN") and
0007 (the ELAN blind spot is gone where the I-SID FDB is read).

**Context.** On a Fabric Engine leaf with flex-UNI ports (an ELAN I-SID with `c-vid`
or `untagged-traffic`) the end-device MACs are learned in the I-SID FDB, `show i-sid
mac-address-entry`, not in `show vlan mac-address-entry`. Until now the after side of a
BOSS/VOSS -> flex-UNI move showed every server as missing or elsewhere, with a note.
And a MAC sent untagged into an ELAN I-SID has no VLAN at all, while this tool keys a
MAC by (MAC, VLAN) (0003).

**Decision.**

* The Fabric Engine adapter also reads `show i-sid mac-address-entry` (parser in
  fabric-weft, `parse_isid_mac_entries`, per 0006) and `show vlan i-sid`. Both are
  optional: an older snapshot without them reads as before.
* An I-SID FDB entry becomes a sighting with `isid` set. Its VLAN is the c-vid the
  learning port carries that I-SID with, else the VLAN of a CVLAN I-SID on that
  switch, else **0**: untagged traffic of an ELAN I-SID. A NON-LOCAL entry is learned
  through the fabric (role `fabric`), like a VLAN FDB entry with a TUNNEL.
* A MAC is "in the expected VLAN" when its VLAN matches, **or** its I-SID is the one
  the expected VLAN maps to. The VLAN -> I-SID pairs come from the switches' own
  `show vlan i-sid` (before and after), overridden by the caller: `--isid-map
  VLAN=ISID` standalone, the cabling sheet's `VLAN -> I-SID` column from
  switch-migrator (a VLAN the sheet pairs with two I-SIDs is left out).
* Untagged I-SID MACs with no pair are named in the notes, with the option that fixes
  it. The ELAN note now only appears for a switch whose I-SID FDB was not read.

**Evidence.** The table's header and a NON-LOCAL row are from a real 9.4 capture
(switch-migrator GNS3 round 5). A LOCAL row, the one this decision depends on, is
from Extreme KB 000121112 only: the GNS3 image does not learn on a flex-UNI port
(round 6). switch-migrator's CAPTURE-REQUESTS C5 asks for one from production.

**Consequences.** On a flex-UNI leaf a server comes back `found` instead of `missing`.
A wrong VLAN -> I-SID pair would make a MAC in the wrong service look found; the pairs
used are the switches' own or the sheet's, never a guess.
