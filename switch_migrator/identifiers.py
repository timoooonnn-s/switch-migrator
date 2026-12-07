"""What in switch output looks like an identity - and what the anonymiser left.

`anonymize.py` replaces what it recognises. This module is the vocabulary it
recognises WITH, and the same vocabulary is then used the other way round: over
the finished copy, to list what came through unchanged.

That second pass is the point. The anonymiser is best effort by nature - a
banner, a port name nobody filled in the way the parser expects, a serial under
a label this tool has never seen - and "best effort, skim it" is not a review
anyone can actually do over four thousand lines of running-config. So the run
ends with a short list: every token that is still exactly what the capture said,
and looks like it names something. That list is what a human can check.

A token is only reported when it is IDENTICAL in the input and the output at the
same place. Anything the anonymiser already replaced is, by construction, not a
finding - which is what keeps the list short enough to read.

The list therefore quotes real values out of the real capture. It is written
BESIDE the anonymised folder, never inside it: the folder is what leaves the
building, the list is what stays.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# IPv6
# ---------------------------------------------------------------------------
# Everything colon-separated and hex-ish is a candidate; `looks_like_ipv6` then
# throws out the two shapes that share the spelling: a MAC address and a clock.
IPV6 = re.compile(r"(?<![\w:.])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}"
                  r"(?:%[A-Za-z0-9_.-]+)?(?![\w:.])")
_MAC_SHAPED = re.compile(r"^(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$")
_CLOCK_SHAPED = re.compile(r"^\d{1,2}:\d{2}(?::\d{2})?$")
IPV6_GROUPS = 8
_IPV6_GROUP_HEX = 4
# the first group of these is the shape of the address, not whose it is
IPV6_KEPT_PREFIXES = ("fe80", "ff02", "ff00")


def looks_like_ipv6(value: str) -> bool:
    """Is this candidate really an IPv6 address, and one worth replacing?

    An all-zero address is left out: `0:0:0:0:0:0:0:0` is how LLDP says a
    neighbour has no IPv6 address, and the parsers read that answer.
    """
    body = value.split("%", 1)[0]
    if _MAC_SHAPED.match(body) or _CLOCK_SHAPED.match(body):
        return False
    if "::" in body:
        head, _, tail = body.partition("::")
        groups = [g for g in (*head.split(":"), *tail.split(":")) if g]
        if len(groups) > IPV6_GROUPS - 1:
            return False
    else:
        groups = body.split(":")
        if len(groups) != IPV6_GROUPS or "" in groups:
            return False
    if not all(len(g) <= _IPV6_GROUP_HEX for g in groups):
        return False
    return any(g.strip("0") for g in groups)


# ---------------------------------------------------------------------------
# the prompt of a terminal session
# ---------------------------------------------------------------------------
# `fe-01:1#show vlan basic`, `gx-11-s72-p1:1(config-if)#flex-uni enable`,
# `sw-1:1(elan:2500695)#c-vid 695 port 1/18`, a BOSS `switch-1>`. The host is
# group 1, because this is also how the anonymiser LEARNS a name
# (`anonymize._NAME_LINES`) and how `paste_log` finds the commands in a session
# log - one spelling of the prompt for both, so neither can drift.
#
# The brackets are the part that matters. Until 2026-12-06 the anonymiser's own
# pattern required the sigil straight after the optional unit number, so it
# knew the enable prompt and not the config prompt - and a pasted config
# session, every line of which is in `(config)` or `(config-if)`, carries the
# switch's name on every one of them and nowhere else: no `sysname :` line, no
# JSON key, nothing in the file name. A 326-line paste log went through the
# anonymiser with the hostname on 138 lines, under a review list that said
# nothing came through unchanged.
#
# A digit may start the host: a box that never got a name answers as its model
# (`5520-24T-FabricEngine`). That one is replaced like any other, because the
# model is in the capture under its own label (`show sys-info`) where it is
# kept - so nothing a vendor needs is lost by renaming the prompt, and a gate
# that keeps a hostname because it LOOKS like a model is a gate with a hole in
# it the shape of whatever a site names its switches.
PROMPT = re.compile(r"(?m)^(?P<host>[A-Za-z0-9][A-Za-z0-9._-]{2,})"
                    r"(?::(?P<unit>\d+))?"
                    r"(?:\((?P<mode>[^)\n]*)\))?"
                    r"(?P<sigil>[#>])(?P<rest>.*)$")


# ---------------------------------------------------------------------------
# addresses people type: mail, web, DNS
# ---------------------------------------------------------------------------
EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+(?![\w.-])")
URL = re.compile(r"(?i)\b(?:https?|s?ftp|tftp|ldaps?)://\S+")
_DOMAIN = re.compile(r"(?<![\w.@-])([A-Za-z][\w-]*(?:\.[A-Za-z0-9][\w-]*)+)(?![\w.-])")
_TLD_MIN, _TLD_MAX = 2, 24
# a dotted token is usually a file in a capture folder, not a host
FILE_SUFFIXES = {
    "txt", "cfg", "log", "json", "csv", "md", "yaml", "yml", "py", "sh", "xlsx",
    "xls", "html", "htm", "xml", "zip", "tar", "gz", "tgz", "png", "jpg", "pdf",
    "out", "conf", "ini", "bak", "old", "tmp", "dat", "pcap", "pem", "crt",
    "cer", "key", "pub", "tgt", "img", "bin", "exe", "sql", "rtf", "docx",
}
# the vendor's own addresses: in every capture, and nobody's secret
VENDOR_DOMAINS = (
    "extremenetworks.com", "extremecloudiq.com", "avaya.com", "nortel.com",
    "nortelnetworks.com", "ietf.org", "iana.org", "ieee.org", "example.com",
    "example.org", "localhost", "localdomain",
)


def domains(line: str) -> list[str]:
    """Dotted names in `line` that look like a host or a domain.

    A file name is not one - a capture folder is full of `show_vlan_basic.txt` -
    and neither is the vendor's own web address.
    """
    out = []
    for found in _DOMAIN.finditer(line):
        token = found.group(1)
        labels = token.split(".")
        tld = labels[-1].lower()
        if tld in FILE_SUFFIXES or not tld.isalpha():
            continue
        # a label that is only digits means a version or a build, not a host:
        # 'FEGNS3.9.4.0.0.GA' is an image name
        if any(label.isdigit() for label in labels):
            continue
        if not _TLD_MIN <= len(tld) <= _TLD_MAX:
            continue
        if any(token.lower().endswith(d) for d in VENDOR_DOMAINS):
            continue
        out.append(token)
    return out


# ---------------------------------------------------------------------------
# the name of the file a capture was saved as
# ---------------------------------------------------------------------------
# `gx-11-s72-p1_show_mlt.txt`, `fe-01_show_running_config.txt`,
# `node-b_config.txt`: the device, then the command, which is how a capture
# saved by hand is named - D28 called it "the normal way", and this
# repository's own lab fixtures are named like that.
#
# `anonymize_tree` learns a device from the FOLDERS a file sits in and never
# from the file's own name, so a folder of hand-saved captures came out of the
# anonymiser with the real switch in every file name - contents clean, review
# list empty, "2 file(s) anonymised" on the console. D28 found the same leak
# from the other side (a learned name was not replaced inside a file name,
# because `_` is a word character) and fixed the replacing; nothing taught the
# name in the first place when the file was the only place it appeared.
#
# Only the chunks BEFORE the command are a name, and only when a command is
# there to mark them. Guessing further would be worse than not guessing: a
# chunk learned by mistake is replaced everywhere in the capture's text, so
# `basic` out of `show_vlan_basic` would rewrite the word wherever the switch
# printed it. Where there is no marker this returns nothing and the file name
# is left to the patterns that read the file's contents.
_COMMAND_CHUNKS = frozenset({"show", "shw", "display", "dir", "running-config",
                             "running", "config", "cfg"})


def names_in_file_name(name: str) -> list[str]:
    """The device a capture's file name starts with, '' if it does not."""
    stem = name.rsplit(".", 1)[0] if "." in name else name
    chunks = stem.split("_")
    for at, chunk in enumerate(chunks):
        if chunk.lower() in _COMMAND_CHUNKS:
            return chunks[:at]
    return []


# ---------------------------------------------------------------------------
# free text: a label with a value, and anything in quotes
# ---------------------------------------------------------------------------
# labels that hold something about the place or the owner rather than the
# configuration. `serial` is here because this is where serials actually live:
# `CardSerial#`, `Vendor Serial`, `Ps#1 Serial Number` - never at line start.
# `description` is deliberately NOT here. On this gear it is the vendor's own
# hardware text - 'CardDescription', 'Ps#1 Description : 1100W AC Power Supply' -
# so it would be on this list after every single run, and a list with a
# permanent false entry is a list people stop reading. A port's free text on
# VOSS and ERS is `name "..."`, which is replaced rather than reported.
LABELS = ("serial", "asset", "owner", "contact", "location",
          "customer", "tenant", "site", "room", "rack", "building", "floor",
          "cabinet", "comment", "note", "banner", "motd", "department")
# no word boundary before the label: the label is often glued to a prefix, and
# `CardSerial#` is exactly the line a serial hides on.
_LABELLED = re.compile(
    r"(?i)^[^:\n]{0,80}?(" + "|".join(LABELS) + r")\b[^:\n]{0,24}?[:=][ \t]*(\S.*?)[ \t]*$")
# where a thing physically is, written as prose rather than under a label:
# 'Rack B12, hall 4' in a note, 'in DC2 next to the old stack' in a banner.
# Nothing replaces this - it is a sentence - so the only useful thing to do
# with it is put it in front of a person.
_PLACE_WORDS = "rack|hall|room|floor|cabinet|building|site|dc"
PLACE = re.compile(rf"(?i)\b((?:{_PLACE_WORDS})(?:[ .:#-]{{1,3}}[A-Za-z0-9]|\d)"
                   rf"[\w-]{{0,15}})")

QUOTED = re.compile(r'"([^"\n]{3,})"')
# a quoted value with spaces in it is usually a sentence the switch printed, not
# a name somebody typed. Short ones are still worth a look: 'Acme Corp Hall 4'.
QUOTED_WITH_SPACES_MAX = 24
# values that say "nothing here" rather than naming anything
EMPTY_VALUES = re.compile(r"^(?:n/?a|none|null|-+|0+|up|down|off|on|yes|no|true|false"
                          r"|enabled?|disabled?|\d+|\d+\s*\w{1,8})$", re.IGNORECASE)
MIN_FREE_TEXT = 3


def labelled_value(line: str) -> tuple[str, str] | None:
    """(label, value) when `line` is a label: value line worth a human's eye."""
    found = _LABELLED.match(line)
    if not found:
        return None
    value = found.group(2)
    if len(value) < MIN_FREE_TEXT or EMPTY_VALUES.match(value):
        return None
    return found.group(1).lower(), value


# ---------------------------------------------------------------------------
# the scan
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Finding:
    kind: str
    token: str
    path: str
    line: int

    def where(self) -> str:
        return f"{self.path}:{self.line}"


# in report order: how likely it is to be an identity nobody meant to send.
# 'masked' comes from the anonymiser rather than from a pattern here: a value it
# masked in one place and found again, spelled the same, somewhere else.
KINDS = ("masked", "ipv6", "email", "url", "domain", "label", "place", "quoted")


def is_json(text: str) -> bool:
    return text.lstrip()[:1] in ("{", "[")


def _ipv6_tokens(line: str) -> list[str]:
    return [t for t in IPV6.findall(line) if looks_like_ipv6(t)]


def _quoted_tokens(line: str) -> list[str]:
    out = []
    for token in QUOTED.findall(line):
        if " " in token and len(token) > QUOTED_WITH_SPACES_MAX:
            continue              # a sentence the switch printed, not a name
        if not EMPTY_VALUES.match(token):
            out.append(token)
    return out


# one finder per kind, so adding a kind is a line here and a line in KINDS
_FINDERS: tuple[tuple[str, Callable[[str], Iterable[str]]], ...] = (
    ("ipv6", _ipv6_tokens),
    ("email", EMAIL.findall),
    ("url", URL.findall),
    ("domain", domains),
    ("place", PLACE.findall),
    ("quoted", _quoted_tokens),
)


def _in_line(before: str, after: str, path: str, number: int, *,
             quoted: bool = True) -> Iterator[Finding]:
    """Findings for one line, counting only what the two texts share verbatim.

    `token in before` is the whole discipline: a value the anonymiser changed
    is not here, so the list is only ever about what it left.
    """
    for kind, find in _FINDERS:
        if kind == "quoted" and not quoted:
            continue
        for token in find(after):
            if token in before:
                yield Finding(kind, token, path, number)
    # the label is reported with its value, but it is the VALUE that has to
    # have survived - the label is a word this file printed either way
    pair = labelled_value(after)
    if pair and pair[1] in before:
        yield Finding("label", f"{pair[0]}: {pair[1]}", path, number)


def scan(files: Mapping[str, tuple[str, str]]) -> list[Finding]:
    """Everything identity-shaped that `files` carries UNCHANGED.

    `files` maps a path (the anonymised one, which is what the reader will see)
    to the (before, after) text of that file. Both have the same number of
    lines, because every substitute keeps its length.
    """
    out: list[Finding] = []
    for path in sorted(files):
        before, after = files[path]
        # in JSON every key and every value is quoted, so the quoted-free-text
        # detector reports the whole file: 489 findings for one snapshot, which
        # is a list nobody reads. What names something in JSON is named by its
        # KEY, and `anonymize._json_names` reads those.
        quoted = not is_json(after)
        for number, (was, now) in enumerate(zip(before.split("\n"), after.split("\n"),
                                            strict=True),
                                            start=1):
            out.extend(_in_line(was, now, path, number, quoted=quoted))
    return out


SHOW_PER_KIND = 12


def render(findings: list[Finding], extra: Iterable[str] = ()) -> str:
    """The review list, grouped by kind, one line per distinct value."""
    lines = ["Anonymiser review - what came through UNCHANGED",
             "",
             "Every line below is still exactly what the capture said. Most will be",
             "harmless (a vendor model, a keyword, an empty label); what is not, fix in",
             "the anonymised folder by hand, or add to --replace and run it again.",
             "",
             "This file quotes the REAL capture. It stays inside; the folder is what goes.",
             ""]
    noted = list(extra)
    while noted and not noted[-1].strip():
        noted.pop()
    if noted:
        lines.extend([*noted, ""])
    if not findings:
        lines.append("Nothing identity-shaped came through unchanged.")
        return "\n".join(lines) + "\n"
    for kind in KINDS:
        of_kind = [f for f in findings if f.kind == kind]
        if not of_kind:
            continue
        first: dict[str, Finding] = {}
        for found in of_kind:
            first.setdefault(found.token, found)
        lines.append(f"## {kind} - {len(first)} distinct, {len(of_kind)} occurrence(s)")
        for token, found in list(first.items())[:SHOW_PER_KIND]:
            lines.append(f"  {token}    [{found.where()}]")
        if len(first) > SHOW_PER_KIND:
            lines.append(f"  ... and {len(first) - SHOW_PER_KIND} more")
        lines.append("")
    return "\n".join(lines) + "\n"
