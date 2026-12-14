CAPTURED FROM A DEVICE - production, 2026-12-14
===============================================

A VSP-7520 DC leaf on Fabric Engine 9.4.2.0, flex-UNI throughout (R9), one leg
of a vIST pair. Anonymised the same way as `ers_794_stack/`.

This is capture C5 (docs/CAPTURE-REQUESTS.md), and it settles follow-up 1: a
real `show i-sid mac-address-entry` with `learned` + `LOCAL` rows on a UNI.
3278 rows - 3192 NON-LOCAL behind Port-1/49, 79 `self` on Port-cpp and
Port-mgmt, 4 IST_PEER, and THREE that are this switch's own.

The doc-derived fixture (`voss_94_doc/`) was wrong about the one thing it
existed to pin. A LOCAL row does not name an interface. It names the BINDING
the MAC arrived on, the way `show i-sid` does:

    2510735  learned  48:df:...  u:1/9          LOCAL
    2500695  learned  48:df:...  u:MLT-408      LOCAL
    2500695  learned  48:df:...  c695:MLT-401   IST_PEER

Read as an interface those keyed as 'name:u:1/9' and 'name:u:MLT-408', so every
flex-UNI MAC of a real leaf landed on no port at all - in the collection, in
the MAC baseline and in the migration-night comparison. fabric-weft now exposes
`IsidMacEntry.endpoint` and both readers use it.

`show i-sid` here also found a second bug: an ELAN whose MLT bindings print on
the first line and whose PORT bindings print on the continuation ('-' above,
'u:1/4,1/9' below). The wrapped cells were joined into '-u:1/4,1/9' and the
WHOLE I-SID was lost - service, name and the only record of its two ports.
Fixed in fabric-weft's table joiner.
