CAPTURED FROM A DEVICE - production, 2026-12-14
===============================================

A two-unit ERS 5952GTS stack, BOSS v7.9.4.013 / FW 7.5.0.4, in service in the
DC being migrated. Anonymised with `switch-migrator anonymize` (the key stayed
at work), plus --replace for the domain and the login.

This is the FIRST real capture of this release family. The one already here,
`ers/`, is the same model on v7.6.9, and almost every table is spelled
differently:

* `show mlt` prints all 64 trunk slots, MODE as a letter ('A'/'B', not
  'Advance'/'Basic'), and a trailing LACP KEY column;
* `show interfaces` prints the SPEED with its unit ('1000Mbps', not '1000');
* `show mac-address-table` names the source as 'Unit:1 Port:11' - and, where
  the number is padded, 'Unit:1 Port: 2';
* `show interfaces gbic-info` prints 'Unit 1' on a line of its own and a BARE
  port number under it, so both uplinks are 'Port  Number     52', and the
  field labels are padded into columns ('GBIC   Type      10GB-SR').

The last two were bugs: both threw the unit away, keyed a stack's ports as bare
numbers, and so matched nothing. See `tests/test_ers_parsers.py` and
`tests/test_migration_sheets.py`.

`show ist`, `show smlt` and `show slt` are all '% Invalid input detected' on
this release - the caret sits just past the word, so each wants a subcommand.
The captures of the three refusals are kept: the tool sends `show ist` to every
ERS and this is what it gets back. The box is a STACK and has no IST, so this
does not answer B1.

`show lldp neighbor` IS here, with its PortDesc masked
-----------------------------------------------------
Its PortDesc carried a THIRD PARTY's name, service id and site code in free text
('Customer[...] SID[...] Site[...]'), which the anonymiser left untouched and
did not even report. The engineer's decision (2026-12-14, D49) was to mask the
whole value, so that is what is in the file: the label, the length and the word
spacing, and 'x' for every other character. Everything a parser reads - Port,
ChassisId, PortId, SysName, SysCap, SysDescr - is intact, and
`parse_lldp_neighbors` reads all four neighbours off it.
