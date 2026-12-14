"""Anonymise captured CLI output so it can leave the building.

    switch-migrator anonymize RAW_DIR OUT_DIR
    switch-migrator anonymize show_running_config.txt config-anon.txt

Built for the capture requests in docs/CAPTURE-REQUESTS.md: the tool's parsers
are tested against real output, and real output names the company's switches,
servers, addresses and secrets. Everything that is replaced keeps its LENGTH and
its shape, because several tables are read by column position - a name two
characters shorter shifts every column after it, and the capture would no
longer test what it was taken to test.

What is replaced, consistently across every file of the folder (the same input
always gives the same output within one run, so an LLDP neighbour still matches
the other switch's own sysname):

* names - switch names (sys-info, LLDP, SPBM HOST_NAME, the folder names),
  port names, VLAN and I-SID names, serials, the domain name: each character
  becomes another of its class (letter, digit), separators stay, and a letter
  outside ASCII becomes an ASCII one. The mapping is prefix-preserving, so a
  name a table cut short still matches the full one.
* IPv4 addresses - octet by octet with the same number of digits, prefix-
  preserving (hosts of one subnet stay in one subnet). Masks and software
  versions ('software version : 9.4.0.0', 'SW:v7.6.9.012') are left alone -
  by the word in front of them, once for the whole run. Brackets alone are not
  that word: '(10.125.36.220)' is how a session log names the switch it opened.
* IPv6 addresses - group by group, same width, same `::`. An all-zero address
  is left alone: that is how LLDP says a neighbour has none.
* MAC addresses - the vendor part (OUI) is kept, the rest replaced.
* mail addresses, location and contact, and an LLDP neighbour's port
  description: masked.
* secrets - keys, passwords, communities, SNMP users: masked with 'x'.

What is NOT touched: port numbers, VLAN ids, I-SIDs, MLT ids, models,
releases, keywords - the structure the parsers are tested on.

Three things make the result checkable rather than merely hoped for:

1. Every file is read as text if it IS text, whatever it is called. A file that
   is not text is NOT copied - it is named in the summary and left behind.
   Nothing lands in the anonymised folder without having been through here.
2. The finished copy is read back and searched for every value that was
   replaced. A survivor is a leak, it is reported with its file and line, and
   the run exits non-zero.
3. What the anonymiser does not recognise is listed. `identifiers.py` scans the
   copy for anything identity-shaped that came through unchanged - mail
   addresses, domains, labels like `CardSerial#`, quoted free text - and writes
   it to `<target>-review.txt`, BESIDE the folder, never inside it. That list is
   the review; the folder is what leaves.

A name is replaced only if something LEARNED it, and point 2 looks for the
values that were replaced - so a name no learner reads is a name the read-back
never looks for. That is the whole of D45: four leaks came out of here under a
review list that reported nothing, each one a device name sitting where no
learner was looking (a config-mode prompt, a file name, our own generated
headers, the far end of a link). Anything this tool writes itself is therefore
learned from by name, because we own the shape - and the files it writes are
swept as a test, not only the captures it reads.

Still best effort, and the login banner is where that bites. Be precise about
which banner, because the two are not alike:

* in a RUNNING-CONFIG, a banner is masked whole, both spellings - `banner motd
  "..."` on VOSS, `banner <n> "..."` on ERS/BOSS - because `banner` is one of
  the keywords in `_SECRET_LINE`. The two production captures carry 20 such
  lines between them and every value in them is 'x'. This is handled.
* PRINTED at login, in a session log, it is not. There is no keyword in front
  of it: it is prose between two rules of asterisks, so nothing substitutes it
  and - this is the part the review list does not cover - nothing reports it
  either. `identifiers.py` scans for identity-SHAPED text, and a sentence like
  'Property of <a real company> - unauthorised access prohibited' has no shape:
  no label, no colon, no quotes. A line of the same banner that happens to read
  'Site contact: <a name>, <a phone number>' IS listed, because of the colon.
  So the one example this caveat used to give - "a banner that names a customer
  in a sentence" - was the one case it wrongly claimed the review list caught.

For a printed banner the answer is `--replace`, used deliberately, before the
capture leaves. Nothing here detects it for you.

It is latent rather than live: no capture in this repository is a session log,
so no run has met one. Making the review list report the prose above a session
log's first prompt is the fix, and it waits on one real session log to know what
the fence around a banner actually looks like - guessing in the anonymiser
either leaks or mangles a capture, and both are expensive.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import re
import secrets
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from switch_migrator import identifiers
from switch_migrator.identifiers import (
    EMAIL,
    IPV6,
    IPV6_KEPT_PREFIXES,
    Finding,
    looks_like_ipv6,
)
from switch_migrator.parsers.common import parse_lldp_neighbors, parse_lldp_neighbors_summary

# shorter than this, a 'name' is too likely to be an ordinary word or keyword
MIN_NAME = 3
KEY_BYTES = 32
_RULE_RE = re.compile(r"\s*[-=]{10,}\s*")
# how much of a file is read to decide whether it is text, and how much
# undecodable content a text file may still have (a latin-1 umlaut or two)
SNIFF_BYTES = 8192
BAD_CHAR_SHARE = 0.01

# vendor defaults and names built from numbers: nothing to hide, and replacing
# a word like 'Default' everywhere would also rewrite labels the parsers read
_HARMLESS = re.compile(
    r"^(?:default|vlan[ #-]*\d*|i-?sid[ #-]*\d*|isid-\d+|trunk ?#?\d*|mlt-?\d*"
    r"|bvlan-?\d*|onboarding i-sid|v?ist|none|n/a|-+|\d+"
    # bare CLI words. A name is learned from a table cell or a prompt, and both
    # can hand over a keyword: `end#node b` in a pasted transcript taught one
    # run that `end` was a device, and `end` is a line of every ERS config.
    # Rewriting it would damage the capture without hiding anything.
    r"|end|exit|quit|logout|enable|disable[d]?|enabled|config(?:ure)?|terminal"
    r"|show|all|any|true|false|yes|port|ports|name|type|static|dynamic|local"
    r"|remote|auto|both|out|off|tagged|untagged|access|trunk|normal|norm"
    r")$", re.IGNORECASE)

# words kept inside a name because the tool reads them: an MLT is an IST by
# its name, a port is an uplink by its neighbour matching 'core-*' / 'dvr-*',
# a VLAN is excluded by 'quarant*'. Roles, not identities.
KEEP_WORDS = {"ist", "vist", "smlt", "core", "dvr", "agg", "uplink", "spine", "leaf",
              "quarantine", "quarantaine"}

# table columns whose cells are names
_NAME_COLUMNS = ("SYSNAME", "HOST_NAME", "DEST-SYSNAME", "VLAN NAME", "I-SID NAME",
                 "ISID NAME", "NAME", "SERIAL#")
# label: value lines whose value is a name
_NAME_LINES = (
    re.compile(r"(?im)^[ \t]*sys\s*name\s*:[ \t]*(\S.*?)[ \t]*$"),
    re.compile(r'(?m)^[ \t]*prompt\s+"([^"]+)"'),
    re.compile(r'(?m)^[ \t]*snmp-server name\s+"([^"]+)"'),
    re.compile(r"(?m)^[ \t]*sys[ -]name\s+(\S+)"),
    re.compile(r'(?m)^[ \t]*(?:vlan name\s+\d+|name port\s+\S+|name)\s+"([^"]+)"'),
    re.compile(r'(?m)^[ \t]*vlan create\s+\S+\s+name\s+"([^"]+)"'),
    re.compile(r'(?m)^[ \t]*(?:mlt\s+\d+\s+(?:enable\s+)?name|i-sid name\s+\d+)\s+"([^"]+)"'),
    re.compile(r"(?m)^[ \t]*ip (?:domain-name|domain name)\s+(\S+)"),
    # a serial is never at the start of its line: '#  CardSerial#  : SIM...',
    # 'Vendor Serial:  XYZ0001', 'Ps#1 Serial Number: ...'
    re.compile(r"(?im)^[^:\n]{0,60}serial\s*(?:#|number|num)?\s*[:=][ \t]*(\S.*?)[ \t]*$"),
    # the prompt of a pasted terminal session - `fe-01:1#show vlan basic`,
    # `gx-11-s72-p1:1(config-if)#flex-uni enable`. In a session log this is the
    # ONLY place the switch's name appears, so this one pattern is the whole
    # difference between an anonymised paste log and one with the hostname on
    # every line (`identifiers.PROMPT` says what went wrong when it did not
    # know the `(config)` brackets).
    identifiers.PROMPT,
    # the login in a path: a snapshot's `meta.config`, a manifest, a prompt
    re.compile(r"(?:/home/|/Users/|\\Users\\)([^/\\\s\"']+)"),
    # The headers THIS TOOL writes. A generated config, a neutralised extract,
    # an I-SID worksheet and an adopted worksheet each name the switch they are
    # for in their first lines and nowhere else in the file, and the file is
    # called `<switch>.cfg` - so a user who sends one ("is this config right?")
    # sends the name with it, twice. Our own formats, so this is a list rather
    # than a guess, the same reasoning as `_JSON_NAME_KEYS` below. A switch
    # name has no spaces in it, which is what lets one pattern do for four
    # headers that punctuate differently.
    re.compile(r"(?im)^#\s*(?:new switch config|adopted from"
               r"|i-sid decision worksheet|source switch)\s*[-:]?\s*(\S+)"),
    # ...and the vIST peer, named in the same header's prose: `# From the plan:
    # 5 link(s) from ers-1; SMLT peer gx-11-s72-p2`. Prose is best effort in
    # general (D28) - this sentence is not, because this tool writes it.
    re.compile(r"(?im)\bsmlt peer\s+(\S+)"),
)
# ...and the lines of ours whose value is a LIST of names. Kept apart from
# `_NAME_LINES` because each value has to be split on its commas, and splitting
# every learned value would take a VLAN name like `hall 4, rack B` apart as
# well.
#
#   from the plan      the OLD switches: `# From the plan: 5 link(s) from
#                      ers-1, ers-2; SMLT peer ...`
#   `<-` and far end   the far end of a link, which is a SERVER's name rather
#                      than a switch's: `# 1/24 <- ers-1 1/1 (esx-prod-07) -
#                      single-homed` per port, `#   far end: nas-backup-02` on
#                      an MLT. Both come from LLDP, so in a raw capture folder
#                      the neighbour tables teach them - but a generated `.cfg`
#                      sent on its own ("is this config right?") carries no
#                      LLDP table, and then this is the only place the name is.
_NAME_LIST_LINES = (
    re.compile(r"(?im)^#\s*from the plan:[^\n]*?\blink\(s\) from\s+([^;\n]+)"),
    re.compile(r"(?m)^#\s*\S+\s*<-\s*\S+\s+\S+\s+\(([^)\n]+)\)"),
    re.compile(r"(?im)^#\s*far end:[ \t]*(\S.*?)[ \t]*$"),
)
# label: value lines whose whole value is masked
_MASK_LINES = (
    re.compile(r"(?im)^[ \t]*sys\s*(?:location|contact)\s*:[ \t]*(\S.*?)[ \t]*$"),
    re.compile(r'(?m)^[ \t]*snmp-server (?:location|contact)\s+"([^"]*)"'),
    # An LLDP neighbour's port description is free text written on a device we
    # do not own, and on a managed CPE it is a service record:
    #     PortDesc:  IfType[Customer:Branch] Customer[<a real company>]
    #                SID[CPE1410...] Site[ZRH6] Comment[...]
    # That is a THIRD PARTY's name, service id and site code. It sits under a
    # label nothing learns, so it came through untouched and was not even on the
    # review list, while every structured field of the same block - SysName,
    # ChassisId, the addresses - was substituted correctly, which is what hid it
    # (D49). Masked WHOLE, on the engineer's decision 2026-12-14. Nothing in
    # either tool reads `port_description`, so the price is a capture losing a
    # neighbour's model and port, against a customer's name leaving the site.
    # VOSS spells the label `PortDescr`, ERS/BOSS `PortDesc`.
    re.compile(r"(?im)^[ \t]*port[ \t]*descr?[ \t]*:[ \t]*(\S.*?)[ \t]*$"),
)
# config lines that carry secrets, and the words a secret follows
# `snmp-server name` is the device's OWN name on ERS/BOSS: masking it would
# leave the one switch in the folder whose sysname no LLDP neighbour matches.
_NOT_SECRET_LINE = re.compile(r"^\s*snmp-server\s+(?:name|view)\b", re.IGNORECASE)
_SECRET_LINE = re.compile(
    r"^\s*(?:radius|tacacs|snmp-server|password|username|enable|ntp|aaa|eap|ssh|"
    r"web-server|ipsec|isis|ip ospf|cli password|banner|logging)\b", re.IGNORECASE)
_SECRET_AFTER = re.compile(
    r"(?i)\b(key|key-string|password|secret|community|md5|sha|sha1|sha256|aes|des|"
    r"3des|aes128|aes256|auth|priv|authentication-key|user)\s+(\"[^\"]*\"|\S+)")
_QUOTED = re.compile(r'"([^"]*)"')


# A snapshot keeps a WHOLE running-config as one JSON string, where the
# newlines are `\n` escapes - so every line-anchored pattern in this file
# (`_NAME_LINES`, `_MASK_LINES`, and the secret pass, which works line by line)
# sees one enormous line and matches nothing in it. Measured 2026-12-06: a
# `--save-snapshot --extract-config` file came out of here with `snmp-server
# name`, `prompt`, `snmp-server location`, `snmp-server contact` and two RADIUS
# keys in clear - under a summary that said the folder was anonymised, and with
# the leak check silent, because a name that is never learned is never a value
# the read-back looks for. The addresses in it WERE replaced, which is what
# made it look anonymised: the IP and MAC passes are the ones that do not care
# about line starts.
#
# So such a string is lifted out, handled as the text it is, and put back.
_JSON_STRING = re.compile(r'"(?:[^"\\\n]|\\.)*"')
# digits between NULs: a mark no pass here can match - the name pass replaces
# learned names only and `_HARMLESS` never learns a bare number, and the
# address passes need a dot, a colon or a hyphen.
_MARK = "\0\0{}\0\0"


def _lift_json_blocks(text: str) -> tuple[str, list[str]]:
    """`text` with each embedded multi-line string marked, and the strings."""
    blocks: list[str] = []

    def take(m: re.Match[str]) -> str:
        literal = m.group(0)
        if "\\n" not in literal:
            return literal
        try:
            decoded = json.loads(literal)
        except ValueError:
            return literal
        blocks.append(decoded)
        return '"' + _MARK.format(len(blocks) - 1) + '"'

    return _JSON_STRING.sub(take, text), blocks


def _is_address(value: str) -> bool:
    """An LLDP neighbour that gave no sysname is reported by its management
    address, so a far-end value can be one. An address is not a name: the IPv4
    and IPv6 passes already handle it, and learning it as a name would take it
    out of its subnet - the IPv4 pass is prefix-preserving, so hosts of one
    subnet stay in one subnet, and the name pass knows nothing of subnets."""
    return bool(_IPV4.fullmatch(value)) or looks_like_ipv6(value)

# JSON - a --save-snapshot file, a MAC snapshot, a manifest - says what a name
# is with a KEY rather than a label, so not one of the line patterns above sees
# it. Without this a snapshot came out of here with every switch name, port
# name, VLAN name and LLDP neighbour intact, under a summary that said it had
# been anonymised.
_JSON_NAME_KEYS = {"name", "names", "host", "hosts", "hostname", "sysname",
                   "sys_name", "lldp_neighbor", "mlt_name", "seen_on",
                   "dvrs_ok", "domain", "serial", "peer"}
# ...but under these a 'name' is this tool's own label for where something came
# from - 'sys-info', 'config', 'vlan-members' - and replacing those would break
# the file it is reading rather than protect anybody.
_JSON_LABEL_KEYS = {"sources", "source", "meta", "bindings", "warnings", "errors"}

# the values an octet of each width can take, so a substitute keeps its width
_OCTET_RANGE = {1: (0, 9), 2: (10, 99), 3: (100, 255)}
# ...and what the FIRST octet may be, which is a different question: a
# substitute starting 224 reads as multicast and one starting 127 as loopback,
# and whoever reads the copy would be chasing an address that never existed.
_LOOPBACK, _MULTICAST = 127, 224
_FIRST_OCTET = {1: [*range(1, 10)], 2: [*range(10, 100)],
                3: [n for n in range(100, _MULTICAST) if n != _LOOPBACK]}
MAX_OCTET = 255
_IPV4 = re.compile(r"(?<![\w.:])(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?![\w.])")
_MASK_OCTETS = {"0", "128", "192", "224", "240", "248", "252", "254", "255"}
# addresses that name no host: every capture may carry them, and a reader of the
# copy would be misled by a substitute
_KEPT_IPV4 = {"0.0.0.0", "127.0.0.1", "255.255.255.255", "224.0.0.5", "224.0.0.6",
              "224.0.0.1", "224.0.0.2", "224.0.0.9", "224.0.0.13", "224.0.0.22"}
# A WORD before the quad says it is a release. Brackets used to count too -
# '(9.4.0.0)' is how a sysDescr prints one - and that rule kept the management
# address of every switch read through a session log: TRuffle writes its header
# as 'host (10.x.y.z) as <login>', and one such line entered the address into
# `versions` for the WHOLE run, so the review list filed it under "kept as
# software versions" and every later occurrence came through in clear as well.
# A release printed in brackets is still kept, by the run-wide set below: a
# capture that prints one always prints it after a cue somewhere too
# ('software version :', 'Build', 'SW:'). A bracket on its own no longer does.
_VERSION_BEFORE = re.compile(
    r"(?i)(?:\bv|sw:|fw:|(?:version|release|build|image|rel)\s*[:=]?\s*)$")
_MAC_COLON = re.compile(r"(?<![\w:-])([0-9a-fA-F]{2}([:-])[0-9a-fA-F]{2}\2[0-9a-fA-F]{2})"
                        r"((?:\2[0-9a-fA-F]{2}){3})(?![\w:-])")
# dotted form, and the IS-IS system id built from it: SPBM log lines and
# `show isis` print `0c03.5436.0084.00`, where the last byte is the selector -
# part of the shape, not part of whose address it is.
_MAC_DOTTED = re.compile(r"(?<![\w.])([0-9a-fA-F]{4}\.[0-9a-fA-F]{2})"
                         r"([0-9a-fA-F]{2}\.[0-9a-fA-F]{4})"
                         r"((?:\.[0-9a-fA-F]{2})?)(?![\w.])")
_HEX_DIGITS = 16
DIGITS = "0123456789"
LETTERS = "abcdefghijklmnopqrstuvwxyz"
HEX = "0123456789abcdef"
# What counts as "a word of its own" when a learned name is looked for. Only
# letters and digits block a match, so `-`, `_` and `.` are separators: that is
# how a capture folder names its files - `fe-01_show_running_config.txt`,
# `gx-11-s72-p1_show_mlt.txt` - and a device name left standing in a FILE name
# is as much a leak as one left in a line. Letters still block, so a learned
# `fab` never touches `fabric`.
_EDGE = (r"(?<![A-Za-z0-9])", r"(?![A-Za-z0-9])")


@dataclass
class Summary:
    files: int = 0
    names: set[str] = field(default_factory=set)
    ips: int = 0
    macs: int = 0
    masked: int = 0
    not_text: list[str] = field(default_factory=list)
    leaks: list[Finding] = field(default_factory=list)
    review: list[Finding] = field(default_factory=list)
    review_file: Path | None = None

    @property
    def clean(self) -> bool:
        """Did everything this tool claims to replace actually get replaced?"""
        return not self.leaks


class Anonymizer:
    """One run's mapping. The key is random unless one is given, and a random
    key is never written anywhere, so the output cannot be mapped back without
    the original."""

    def __init__(self, key: bytes | None = None):
        self.key = key or secrets.token_bytes(KEY_BYTES)
        self.names: set[str] = set()
        # dotted quads seen in a version's place anywhere in this run: kept
        # everywhere afterwards, so one value never has two answers
        self.versions: set[str] = set()
        self.summary = Summary()
        # every original this run actually replaced, for the read-back check
        self.replaced: set[str] = set()
        # free text that was masked: checked too, but softly - see leaks()
        self.masked_text: set[str] = set()

    # -- deterministic, shape-keeping substitutes ---------------------------
    def _digest(self, *parts: str) -> int:
        mac = hmac.new(self.key, "\x00".join(parts).encode(), hashlib.sha256)
        return int.from_bytes(mac.digest()[:8], "big")

    def text(self, value: str, kind: str = "name") -> str:
        """Each letter/digit replaced by ANOTHER one of its class, chosen from
        the prefix up to it: truncations of a name map to truncations of its
        substitute. Separators and spaces stay, so does upper/lower case, and
        so do the KEEP_WORDS the tool's own rules look for.

        "Another" is the part that is load-bearing, and it was not there at
        first. A port named `to-core-01` and the switch `core-01` are both
        learned; the longer name is substituted as a unit, `core` is a
        KEEP_WORD, so only `t`, `o` and the two digits change - and when the
        digits happened to land on themselves, which is one key in a hundred,
        the output still read `mz-core-01` and the real switch name was in the
        copy. A substitute that never reproduces the character it replaces
        cannot do that. The cost is one value out of ten, or one letter out of
        twenty-six, which is nothing.
        """
        kept = {i for m in re.finditer(r"[A-Za-z]+", value)
                if m.group().lower() in KEEP_WORDS for i in range(*m.span())}
        out = []
        for i, ch in enumerate(value):
            if i in kept:
                out.append(ch)
                continue
            n = self._digest(kind, value[:i + 1].lower())
            if ch.isdigit():
                out.append(_unlike(n, ch, DIGITS))
            elif ch.isalpha():
                # a non-ASCII letter is replaced too, and by an ASCII one: an
                # 'ü' left standing is a distinguishing mark of the real name,
                # which is the one thing this is for. One character for one,
                # so a column-aligned table keeps its widths.
                letter = _unlike(n, ch, LETTERS)
                out.append(letter.upper() if ch.isupper() else letter)
            else:
                out.append(ch)
        return "".join(out)

    def ip(self, octets: tuple[str, ...]) -> str:
        """Octet by octet, each from the prefix up to it, each a different
        number of the same width - so two addresses of one subnet keep one
        subnet and no octet of the real address is left standing."""
        out = []
        for i, octet in enumerate(octets):
            n = self._digest("ip", *octets[:i + 1])
            if i == 0:
                values = _FIRST_OCTET[len(octet)]
            else:
                low, high = _OCTET_RANGE[len(octet)]
                values = [*range(low, high + 1)]
            allowed = [v for v in values if str(v) != octet] or values
            out.append(str(allowed[n % len(allowed)]))
        return ".".join(out)

    def ipv6(self, value: str) -> str:
        """Group by group, each from the prefix up to it, so two addresses of
        one subnet keep one subnet. `::`, the zone and the widths stay, and so
        does a link-local or multicast first group: that says what KIND of
        address it is, not whose."""
        body, mark, zone = value.partition("%")
        seen: list[str] = []
        out = []
        for i, group in enumerate(body.split(":")):
            if not group:
                out.append("")
                continue
            seen.append(group.lower())
            if i == 0 and group.lower() in IPV6_KEPT_PREFIXES:
                out.append(group)
                continue
            digits = f"{self._digest('ipv6', *seen):016x}"[:len(group)]
            out.append("".join(d.upper() if c.isupper() else d
                               for d, c in zip(digits, group, strict=True)))
        return ":".join(out) + mark + zone

    def hexpart(self, value: str, prefix: str) -> str:
        """The host half of a MAC address, same width, same separators.

        The case is decided once for the whole value, not per character: a
        digit has no case to copy, so copying it per character turned
        `3A-4F-5E` into `c3-eC-b5`, and a MAC that looks like a typo makes a
        reader doubt the capture rather than read it.
        """
        n = self._digest("mac", prefix.lower(), value.lower())
        digits = f"{n:016x}"
        upper = any(c.isupper() for c in f"{prefix}{value}")
        out, j = [], 0
        for ch in value:
            if ch in ":-.":
                out.append(ch)
                continue
            new = _unlike(int(digits[j % _HEX_DIGITS], _HEX_DIGITS), ch, HEX)
            out.append(new.upper() if upper else new)
            j += 1
        return "".join(out)

    # -- pass 1: learn the names ------------------------------------------
    def learn(self, name: str, *, forced: bool = False) -> None:
        """Remember `name` as something to replace. `forced` is a word the
        person running this named themselves (--replace): their company, a site
        code, a customer. It skips the length and keyword guards, because they
        know their own words better than this file does."""
        name = name.strip().strip('"')
        if not name:
            return
        if forced or (len(name) >= MIN_NAME and not _HARMLESS.match(name)):
            self.names.add(name)

    def learn_from(self, text: str) -> None:
        for block in _lift_json_blocks(text)[1]:
            self.learn_from(block)
        for value in _json_names(text):
            self.learn(value)
        for found in _IPV4.finditer(text):
            if _is_version(found):
                self.versions.add(found.group(0))
        for pattern in _NAME_LINES:
            for found in pattern.finditer(text):
                self.learn(found.group(1))
        for pattern in _NAME_LIST_LINES:
            for found in pattern.finditer(text):
                for value in found.group(1).split(","):
                    if not _is_address(value.strip()):
                        self.learn(value)
        for neighbor in [*parse_lldp_neighbors(text).values(),
                         *parse_lldp_neighbors_summary(text).values()]:
            self.learn(neighbor.sysname)
        for value in _name_cells(text):
            self.learn(value)

    # -- pass 2: rewrite ----------------------------------------------------
    def rewrite(self, text: str) -> str:
        """The whole file, embedded output and all.

        An embedded block is rewritten apart from the file around it rather
        than as part of it, because doing both would rewrite its addresses
        twice - and an address replaced twice no longer matches the same
        address in the `show lldp` capture beside it, which is the one promise
        this file makes about a folder.
        """
        stripped, blocks = _lift_json_blocks(text)
        if not blocks:
            return self._rewrite(text)
        out = self._rewrite(stripped)
        for at, block in enumerate(blocks):
            out = out.replace(_MARK.format(at), json.dumps(self._rewrite(block))[1:-1])
        return out

    def _rewrite(self, text: str) -> str:
        # location/contact before the secret pass: that pass masks every quoted
        # value of an `snmp-server ...` line, and a value masked twice would be
        # recorded as 'xxxx', which is then found again in the next file and
        # reported as a leak of itself.
        for pattern in _MASK_LINES:
            text = pattern.sub(lambda m: self._mask_group(m, "x"), text)
        text = "\n".join(self._secrets(line) for line in text.split("\n"))
        text = EMAIL.sub(self._email_sub, text)
        text = self.replace_names(text)
        text = _IPV4.sub(self._ip_sub, text)
        text = IPV6.sub(self._ipv6_sub, text)
        text = _MAC_COLON.sub(self._mac_colon, text)
        return _MAC_DOTTED.sub(self._mac_dotted, text)

    def _mask_group(self, m: re.Match[str], fill: str) -> str:
        start, end = m.span(1) if m.lastindex else m.span()
        whole = m.group(0)
        offset = m.start()
        self.summary.masked += 1
        value = m.group(1) if m.lastindex else whole
        if _worth_checking(value):
            self.masked_text.add(value)
        return (whole[:start - offset]
                + re.sub(r"\S", fill, whole[start - offset:end - offset])
                + whole[end - offset:])

    def _email_sub(self, m: re.Match[str]) -> str:
        """A mail address names a person. Masked, not substituted: there is no
        shape here the parsers read."""
        self.summary.masked += 1
        self.replaced.add(m.group(0))
        return re.sub(r"[^@.]", "x", m.group(0))

    def _secrets(self, line: str) -> str:
        if _NOT_SECRET_LINE.match(line) or not _SECRET_LINE.match(line):
            return line
        line = _SECRET_AFTER.sub(
            lambda m: m.group(0)[:m.start(2) - m.start()] + _masked(m.group(2)), line)
        masked = _QUOTED.sub(lambda m: '"' + "x" * len(m.group(1)) + '"', line)
        if masked != line:
            self.summary.masked += 1
        return masked

    def replace_names(self, text: str) -> str:
        names = sorted(self.names, key=len, reverse=True)
        if not names:
            return text
        pattern = re.compile(
            _EDGE[0] + "(" + "|".join(re.escape(n) for n in names) + ")" + _EDGE[1],
            re.IGNORECASE)
        by_lower = {n.lower(): n for n in names}

        def sub(m: re.Match[str]) -> str:
            found = m.group(1)
            self.summary.names.add(by_lower.get(found.lower(), found))
            new = self.text(found.lower())
            # keep the case pattern of this occurrence
            out = "".join(c.upper() if o.isupper() else c
                          for c, o in zip(new, found, strict=True))
            if out.lower() != found.lower():
                self.replaced.add(found)
            return out

        return pattern.sub(sub, text)

    def _ip_sub(self, m: re.Match[str]) -> str:
        octets = m.groups()
        # `self.versions` is what makes this consistent: a quad seen as a
        # version ANYWHERE in the run is a version everywhere, so '9.4.0.0' in
        # a sentence is not quietly rewritten in one file and kept in the next.
        # The local test stays for a direct rewrite() call that skipped learning.
        if m.group(0) in _KEPT_IPV4 or m.group(0) in self.versions \
                or all(o in _MASK_OCTETS for o in octets) or _is_version(m):
            return m.group(0)
        if any(int(o) > MAX_OCTET for o in octets):     # not an address at all
            return m.group(0)
        self.summary.ips += 1
        self.replaced.add(m.group(0))
        return self.ip(octets)

    def _ipv6_sub(self, m: re.Match[str]) -> str:
        if not looks_like_ipv6(m.group(0)):
            return m.group(0)
        self.summary.ips += 1
        self.replaced.add(m.group(0))
        return self.ipv6(m.group(0))

    def _mac_colon(self, m: re.Match[str]) -> str:
        self.summary.macs += 1
        self.replaced.add(m.group(0))
        return m.group(1) + self.hexpart(m.group(3), m.group(1))

    def _mac_dotted(self, m: re.Match[str]) -> str:
        self.summary.macs += 1
        self.replaced.add(m.group(0))
        return m.group(1) + self.hexpart(m.group(2), m.group(1)) + m.group(3)

    # -- pass 3: read the copy back ----------------------------------------
    def _surviving(self, pairs: Mapping[str, tuple[str, str]], wanted: Iterable[str],
                   kind: str) -> list[Finding]:
        """Occurrences of `wanted` that are in the output where they were in the
        input - the same value, on the same line, unchanged.

        Position is what makes this check mean anything. Asking only "is this
        original anywhere in the output" also finds the cases where a random
        SUBSTITUTE happens to spell some other original: with a random key per
        run, that turned up about one run in three and reported a leak that was
        not one. A value that is still where it was, on the other hand, is
        exactly the thing this is looking for.
        """
        values = sorted({v for v in wanted if v}, key=len, reverse=True)
        if not values:
            return []
        pattern = re.compile(_EDGE[0] + "(" + "|".join(re.escape(v) for v in values)
                             + ")" + _EDGE[1], re.IGNORECASE)
        out = []
        for path in sorted(pairs):
            before, after = pairs[path]
            for number, (was, now) in enumerate(
                    zip(before.split("\n"), after.split("\n"), strict=True), start=1):
                for found in pattern.finditer(now):
                    if found.group(1) in was:
                        out.append(Finding(kind, found.group(1), path, number))
        return out

    def survived(self, pairs: Mapping[str, tuple[str, str]]) -> list[Finding]:
        """Masked free text that is still readable where the mask did not reach.

        This is a soft finding, not a leak: a sys-location of 'site' or a
        contact of 'contact' is an ordinary word, and the same letters in a
        VLAN name are nobody's address. It goes on the review list for a human
        to judge, which is the only thing that can judge it.
        """
        return self._surviving(pairs, self.masked_text, "masked")

    def leaks(self, pairs: Mapping[str, tuple[str, str]]) -> list[Finding]:
        """Every value this run replaced, looked for where it came from.

        A hit here is a bug in this file, not a judgement call: the value was
        recognised, it was substituted somewhere, and it is still standing
        somewhere else - a second spelling, a line a pattern skipped, a path.
        Names deliberately left alone (KEEP_WORDS: 'core-ist' is all role
        words) are not searched for, because they were never replaced.
        """
        return self._surviving(pairs, self.replaced, "leak")


def _unlike(n: int, original: str, alphabet: str) -> str:
    """A character of `alphabet` chosen by `n`, never the original one.

    The one rule behind every substitute here: a replaced character is really
    replaced. See `Anonymizer.text` for what happens without it.
    """
    choices = [c for c in alphabet if c != original.lower()]
    return choices[n % len(choices)]


def _json_names(text: str) -> list[str]:
    """Names a JSON file carries, found by key rather than by line."""
    if text.lstrip()[:1] not in ("{", "["):
        return []
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, RecursionError, ValueError):
        return []
    out: list[str] = []
    _walk_json(data, (), out)
    return out


def _walk_json(node: object, path: tuple[str, ...], out: list[str]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            _walk_json(value, (*path, str(key).lower()), out)
    elif isinstance(node, list):
        for value in node:
            _walk_json(value, path, out)
    elif isinstance(node, str) and path and path[-1] in _JSON_NAME_KEYS \
            and not set(path) & _JSON_LABEL_KEYS:
        out.append(node)


def _is_version(m: re.Match[str]) -> bool:
    """Is this dotted quad a software version rather than an address?

    By the word before it only. A closing bracket after it is NOT a cue: a
    session log's own header line ends the management address the same way.
    """
    return bool(_VERSION_BEFORE.search(
        m.string[max(0, m.start() - _VERSION_LOOKBACK):m.start()]))


_VERSION_LOOKBACK = 30


# a masked value is free text, not a shape: 'site' or 'up' as a sys-location
# would be searched for in every file and found in a hundred innocent places -
# including, for `snmp-server contact "contact"`, in its own label. Only
# something long enough to be that place's name is worth the read-back.
MIN_CHECKED = 6


def _worth_checking(value: str) -> bool:
    return len(value) >= MIN_CHECKED and any(c.isalpha() for c in value) \
        and set(value.lower()) != {"x"}


def _masked(token: str) -> str:
    if len(token) > 1 and token[0] == token[-1] == '"':
        return '"' + "x" * (len(token) - 2) + '"'
    return "x" * len(token)


def _header_rows(lines: list[str]) -> list[tuple[str, list[str]]]:
    """(header, data rows) of every fixed-width table: the line above a rule,
    and the lines below it up to the next blank line or rule."""
    tables = []
    for i, line in enumerate(lines):
        if i == 0 or not _RULE_RE.fullmatch(line) or _RULE_RE.fullmatch(lines[i - 1]):
            continue
        rows = []
        for row in lines[i + 1:]:
            if not row.strip() or _RULE_RE.fullmatch(row):
                break
            rows.append(row)
        tables.append((lines[i - 1], rows))
    return tables


def _name_cells(text: str) -> list[str]:
    """Cells of the name columns of every table in `text`."""
    values: list[str] = []
    for header, rows in _header_rows(text.splitlines()):
        words = [(m.start(), m.group()) for m in re.finditer(r"\S+", header)]
        for label in _NAME_COLUMNS:
            found = re.search(r"(?<!\S)" + r"\s+".join(map(re.escape, label.split()))
                              + r"(?!\S)", header, re.IGNORECASE)
            if not found:
                continue
            end = next((s for s, _ in words if s >= found.end()), None)
            values.extend(_cell_at(row, found.start(), end) for row in rows)
    return values


def _cell_at(row: str, start: int, end: int | None) -> str:
    """The value at a header column's span, taken as WHOLE words.

    A data row is not always aligned with its own header - `show mlt` prints
    NAME at column 14 of the header and column 10 of the row - so a slice taken
    at the header's offsets can begin and end inside a word. Sliced, that is
    learned as a name: this file once learned that `SRV      access` was a
    device, and replacing it rewrote the TYPE column of the row it came from,
    turning `access` into a six-letter nonsense word. The capture then still
    looked fine and parsed differently, which is the one thing anonymising must
    never do.

    So: the word the column starts in, taken whole however far it runs (a value
    longer than its column is normal), plus any later word that ends STRICTLY
    before the next column begins - which is what a name with spaces in it
    looks like. A word that ends exactly where the next column starts is flush
    against it, and in a row this misaligned that is the tell: `show mlt` row
    10 is `vIST-MLT trunk`, with `trunk` ending on the column of `TYPE`.
    """
    limit = len(row) if end is None else end
    words = [(m.start(), m.end()) for m in re.finditer(r"\S+", row)]
    at_start = [(a, b) for a, b in words if a <= start < b]
    after = at_start[-1][1] if at_start else start
    inside = [(a, b) for a, b in words if a >= after and b < limit]
    chosen = at_start + inside
    return row[chosen[0][0]:chosen[-1][1]] if chosen else ""


# --------------------------------------------------------------------------
# text or not
# --------------------------------------------------------------------------

def read_text(path: Path) -> str | None:
    """The file's text, or None when it is not text.

    The suffix is not asked. A capture folder collects `.txt`, `.cfg`, `.log`,
    a `.json` snapshot, notes someone saved as `.md`, a file with no suffix at
    all - and the one thing that must never happen is a file landing in the
    anonymised folder because its name was not on a list. So: a NUL byte in the
    first few KiB, or more than a sliver of undecodable content, means binary;
    everything else is text and goes through the anonymiser.
    """
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if b"\x00" in data[:SNIFF_BYTES]:
        return None
    text = data.decode("utf-8", errors="replace")
    if text.count("�") > max(1, int(len(text) * BAD_CHAR_SHARE)):
        return None
    return text


def key_from(path: Path) -> bytes:
    """The key stored in `path`, written there first if it is not there yet.

    This is how two runs agree: the configs today and the show output next
    week map the same switch to the same substitute only if they share a key.
    The file maps the copy BACK to the real names, so it is as sensitive as the
    captures themselves and never leaves with them.
    """
    if path.exists():
        key = bytes.fromhex(path.read_text(encoding="utf-8").strip())
        if len(key) != KEY_BYTES:
            raise ValueError(f"{path}: not a {KEY_BYTES}-byte anonymiser key")
        return key
    key = secrets.token_bytes(KEY_BYTES)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(mode=0o600)
    path.write_text(key.hex() + "\n", encoding="utf-8")
    return key


# --------------------------------------------------------------------------
# the run
# --------------------------------------------------------------------------

def _review_path(dst: Path) -> Path:
    return dst.parent / f"{dst.name}-review.txt"


def _finish(anon: Anonymizer, dst: Path,
            pairs: dict[str, tuple[str, str]]) -> Summary:
    """Read the copy back, scan it, and write the review beside it."""
    summary = anon.summary
    summary.leaks = anon.leaks(pairs)
    summary.review = [*anon.survived(pairs), *identifiers.scan(pairs)]
    notes = []
    if anon.versions:
        notes.append("## kept as software versions, not addresses "
                     "(seen after 'version'/'release'/'build' somewhere in this run)")
        notes.append("  " + ", ".join(sorted(anon.versions)))
        notes.append("")
    if summary.not_text:
        notes.append("## not text - NOT copied, look at these yourself")
        notes.extend(f"  {name}" for name in summary.not_text)
        notes.append("")
    if summary.leaks:
        notes.append(f"## LEAK - {len(summary.leaks)} occurrence(s) of a value this run "
                     f"replaced elsewhere and missed here")
        notes.extend(f"  {f.token}    [{f.where()}]" for f in summary.leaks[:LEAKS_SHOWN])
        if len(summary.leaks) > LEAKS_SHOWN:
            notes.append(f"  ... and {len(summary.leaks) - LEAKS_SHOWN} more")
        notes.append("")
    summary.review_file = _review_path(dst)
    summary.review_file.write_text(identifiers.render(summary.review, notes),
                                   encoding="utf-8")
    return summary


LEAKS_SHOWN = 20
# the file and folder NAMES are device names too, so they are read back as one
# more "file": the list of paths before against the list of paths after
_PATHS = "(the file and folder names)"


def anonymize_tree(src: Path, dst: Path, key: bytes | None = None, *,
                   replace: Iterable[str] = ()) -> Summary:
    """Copy `src` to `dst` with every text file anonymised. `dst` must not
    exist: an anonymised copy never overwrites anything."""
    if not src.is_dir():
        raise ValueError(f"{src} is not a folder")
    _check_target(dst)
    anon = Anonymizer(key)
    for word in replace:
        anon.learn(word, forced=True)
    files = sorted(p for p in src.rglob("*") if p.is_file())
    texts: dict[Path, str] = {}
    for path in files:
        text = read_text(path)
        if text is None:
            continue
        texts[path] = text
        anon.learn_from(text)
    # folder names are device names, and so is the start of a file called
    # `<device>_show_<something>` - the way a capture saved by hand is named,
    # and for such a file the only place the name appears at all
    for path in files:
        relative = path.relative_to(src)
        for part in relative.parts[:-1]:
            anon.learn(part)
        for part in identifiers.names_in_file_name(relative.name):
            anon.learn(part)
    pairs: dict[str, tuple[str, str]] = {}
    was, now = [], []
    for path in files:
        before = path.relative_to(src)
        relative = Path(*[anon.replace_names(part) for part in before.parts])
        was.append(str(before))
        now.append(str(relative))
        if path not in texts:
            anon.summary.not_text.append(str(relative))
            continue
        target = dst / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        out = anon.rewrite(texts[path])
        target.write_text(out, encoding="utf-8")
        anon.summary.files += 1
        pairs[str(relative)] = (texts[path], out)
    pairs[_PATHS] = ("\n".join(was), "\n".join(now))
    dst.mkdir(parents=True, exist_ok=True)
    return _finish(anon, dst, pairs)


def anonymize_file(src: Path, dst: Path, key: bytes | None = None, *,
                   replace: Iterable[str] = ()) -> Summary:
    """One file - a running-config someone saved by hand - into one new file."""
    if not src.is_file():
        raise ValueError(f"{src} is not a file")
    _check_target(dst)
    text = read_text(src)
    if text is None:
        raise ValueError(f"{src} is not text - nothing here can read it")
    anon = Anonymizer(key)
    for word in replace:
        anon.learn(word, forced=True)
    anon.learn_from(text)
    for part in identifiers.names_in_file_name(src.name):
        anon.learn(part)          # `gx-11_show_mlt.txt`: the device is the name
    out = anon.rewrite(text)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(out, encoding="utf-8")
    anon.summary.files = 1
    return _finish(anon, dst, {dst.name: (text, out),
                               _PATHS: (src.name, dst.name)})


def _check_target(dst: Path) -> None:
    if dst.exists():
        raise ValueError(f"{dst} exists - pick a new name for the anonymised copy")


def _words_from(path: Path) -> list[str]:
    """--replace-file: one word per line, '#' comments and blanks ignored."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [w for w in (line.split("#", 1)[0].strip() for line in lines) if w]


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="switch-migrator anonymize",
        description="Anonymise captured CLI output - a --save-raw folder, a MAC "
                    "snapshot, a folder of .txt captures, or a single file - into a "
                    "new folder or file, keeping every replaced value's length.")
    parser.add_argument("source", type=Path, help="the folder or file to anonymise")
    parser.add_argument("target", type=Path, help="where the copy goes (must not exist)")
    parser.add_argument("--replace", action="append", default=[], metavar="WORD",
                        help="also replace this word everywhere - your company, a site "
                             "code, a customer. Repeatable; no length or keyword guard.")
    parser.add_argument("--replace-file", type=Path, metavar="FILE",
                        help="a file of such words, one per line ('#' comments ignored)")
    parser.add_argument("--key-file", type=Path, metavar="FILE",
                        help="reuse (or create) the mapping key here, so a later run "
                             "maps the same switch to the same substitute. The file "
                             "maps the copy back: keep it, never send it.")
    args = parser.parse_args(argv)
    words = list(args.replace)
    try:
        if args.replace_file:
            words += _words_from(args.replace_file)
        key = key_from(args.key_file) if args.key_file else None
        run = anonymize_file if args.source.is_file() else anonymize_tree
        summary = run(args.source, args.target, key, replace=words)
    except (ValueError, OSError) as exc:
        print(f"error: {exc}")
        return 2
    _report(summary, args.target)
    return 0 if summary.clean else 1


def _report(summary: Summary, target: Path) -> None:
    print(f"{summary.files} file(s) anonymised into {target}")
    print(f"  {len(summary.names)} name(s), {summary.ips} address(es), "
          f"{summary.macs} MAC address(es), {summary.masked} masked value(s)")
    if summary.not_text:
        print(f"  NOT copied, not text ({len(summary.not_text)}): "
              f"{', '.join(summary.not_text[:NOT_TEXT_SHOWN])}")
    print(f"  review list: {summary.review_file} "
          f"({len(summary.review)} unchanged value(s) worth a look)")
    print("  the review list quotes the real capture - it stays, the folder goes")
    if not summary.clean:
        print(f"\nDO NOT SEND {target} YET: {len(summary.leaks)} occurrence(s) of a "
              f"value that was replaced elsewhere came through here. They are at the "
              f"top of the review list.")


NOT_TEXT_SHOWN = 6
