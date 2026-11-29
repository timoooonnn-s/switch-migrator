"""Anonymise a folder of captured CLI output so it can leave the building.

    switch-migrator anonymize RAW_DIR OUT_DIR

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
  port names, VLAN and I-SID names, the domain name: each character becomes
  another of its class (letter, digit), separators stay, and a letter outside
  ASCII becomes an ASCII one. The mapping is prefix-preserving, so a name a
  table cut short still matches the full one.
* IPv4 addresses - octet by octet with the same number of digits, prefix-
  preserving (hosts of one subnet stay in one subnet). Masks and software
  versions ('(9.4.0.0)', 'SW:v7.6.9.012') are left alone.
* MAC addresses - the vendor part (OUI) is kept, the rest replaced.
* serial numbers, location and contact.
* secrets - keys, passwords, communities, SNMP users: masked with 'x'.

What is NOT touched: port numbers, VLAN ids, I-SIDs, MLT ids, models,
releases, keywords - the structure the parsers are tested on.

Best effort, not a guarantee: free text the tool does not recognise as a name
(a banner, a description that names a customer) passes through. The summary
says what was replaced; skim the result before sending it.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import re
import secrets
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from switch_migrator.parsers.common import parse_lldp_neighbors, parse_lldp_neighbors_summary

# files read and rewritten as text; everything else is copied as it is
TEXT_SUFFIXES = {".txt", ".cfg", ".log", ".json", ".csv", ".yaml", ".yml"}
# shorter than this, a 'name' is too likely to be an ordinary word or keyword
MIN_NAME = 3
_RULE_RE = re.compile(r"\s*[-=]{10,}\s*")

# vendor defaults and names built from numbers: nothing to hide, and replacing
# a word like 'Default' everywhere would also rewrite labels the parsers read
_HARMLESS = re.compile(
    r"^(?:default|vlan[ #-]*\d*|i-?sid[ #-]*\d*|isid-\d+|trunk ?#?\d*|mlt-?\d*"
    r"|bvlan-?\d*|onboarding i-sid|v?ist|none|n/a|-+|\d+)$", re.IGNORECASE)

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
    re.compile(r"(?m)^[ \t]*sys name\s+(\S+)"),
    re.compile(r'(?m)^[ \t]*(?:vlan name\s+\d+|name port\s+\S+|name)\s+"([^"]+)"'),
    re.compile(r'(?m)^[ \t]*vlan create\s+\S+\s+name\s+"([^"]+)"'),
    re.compile(r'(?m)^[ \t]*(?:mlt\s+\d+\s+(?:enable\s+)?name|i-sid name\s+\d+)\s+"([^"]+)"'),
    re.compile(r"(?m)^[ \t]*ip domain-name\s+(\S+)"),
    re.compile(r"(?im)^[ \t]*serial\s*(?:#|number|num)?\s*[:=][ \t]*(\S.*?)[ \t]*$"),
)
# label: value lines whose whole value is masked
_MASK_LINES = (
    re.compile(r"(?im)^[ \t]*sys\s*(?:location|contact)\s*:[ \t]*(\S.*?)[ \t]*$"),
    re.compile(r'(?m)^[ \t]*snmp-server (?:location|contact)\s+"([^"]*)"'),
)
# config lines that carry secrets, and the words a secret follows
_SECRET_LINE = re.compile(
    r"^\s*(?:radius|tacacs|snmp-server|password|username|enable|ntp|aaa|eap|ssh|"
    r"web-server|ipsec|isis|ip ospf|cli password|banner|logging)\b", re.IGNORECASE)
_SECRET_AFTER = re.compile(
    r"(?i)\b(key|key-string|password|secret|community|md5|sha|sha1|sha256|aes|des|"
    r"3des|aes128|aes256|auth|priv|authentication-key|user)\s+(\"[^\"]*\"|\S+)")
_QUOTED = re.compile(r'"([^"]*)"')

# the values an octet of each width can take, so a substitute keeps its width
_OCTET_RANGE = {1: (0, 9), 2: (10, 99), 3: (100, 255)}
MAX_OCTET = 255
_IPV4 = re.compile(r"(?<![\w.:])(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?![\w.])")
_MASK_OCTETS = {"0", "128", "192", "224", "240", "248", "252", "254", "255"}
_VERSION_BEFORE = re.compile(r"(?i)(?:\(|\bv|sw:|fw:|version\s*[:=]?\s*|release\s*)$")
_MAC_COLON = re.compile(r"(?<![\w:-])([0-9a-fA-F]{2}([:-])[0-9a-fA-F]{2}\2[0-9a-fA-F]{2})"
                        r"((?:\2[0-9a-fA-F]{2}){3})(?![\w:-])")
_MAC_DOTTED = re.compile(r"(?<![\w.])([0-9a-fA-F]{4}\.[0-9a-fA-F]{2})"
                         r"([0-9a-fA-F]{2}\.[0-9a-fA-F]{4})(?![\w.])")


@dataclass
class Summary:
    files: int = 0
    names: set[str] = field(default_factory=set)
    ips: int = 0
    macs: int = 0
    masked: int = 0
    skipped: list[str] = field(default_factory=list)


class Anonymizer:
    """One run's mapping. The key is random and never written anywhere, so
    the output cannot be mapped back without the original."""

    def __init__(self, key: bytes | None = None):
        self.key = key or secrets.token_bytes(32)
        self.names: set[str] = set()
        self.summary = Summary()

    # -- deterministic, shape-keeping substitutes ---------------------------
    def _digest(self, *parts: str) -> int:
        mac = hmac.new(self.key, "\x00".join(parts).encode(), hashlib.sha256)
        return int.from_bytes(mac.digest()[:8], "big")

    def text(self, value: str, kind: str = "name") -> str:
        """Each letter/digit replaced by one of its class, chosen from the
        prefix up to it: truncations of a name map to truncations of its
        substitute. Separators and spaces stay, so does upper/lower case, and
        so do the KEEP_WORDS the tool's own rules look for."""
        kept = {i for m in re.finditer(r"[A-Za-z]+", value)
                if m.group().lower() in KEEP_WORDS for i in range(*m.span())}
        out = []
        for i, ch in enumerate(value):
            if i in kept:
                out.append(ch)
                continue
            n = self._digest(kind, value[:i + 1].lower())
            if ch.isdigit():
                out.append(str(n % 10))
            elif ch.isalpha():
                # a non-ASCII letter is replaced too, and by an ASCII one: an
                # 'ü' left standing is a distinguishing mark of the real name,
                # which is the one thing this is for. One character for one,
                # so a column-aligned table keeps its widths.
                letter = chr(ord("a") + n % 26)
                out.append(letter.upper() if ch.isupper() else letter)
            else:
                out.append(ch)
        return "".join(out)

    def ip(self, octets: tuple[str, ...]) -> str:
        out = []
        for i, octet in enumerate(octets):
            n = self._digest("ip", *octets[:i + 1])
            low, high = _OCTET_RANGE[len(octet)]
            out.append(str(low + n % (high - low + 1)))
        return ".".join(out)

    def hexpart(self, value: str, prefix: str) -> str:
        n = self._digest("mac", prefix.lower(), value.lower())
        digits = f"{n:016x}"
        out, j = [], 0
        for ch in value:
            if ch in ":-.":
                out.append(ch)
                continue
            new = digits[j % len(digits)]
            out.append(new.upper() if ch.isupper() else new)
            j += 1
        return "".join(out)

    # -- pass 1: learn the names ------------------------------------------
    def learn(self, name: str) -> None:
        name = name.strip().strip('"')
        if len(name) >= MIN_NAME and not _HARMLESS.match(name):
            self.names.add(name)

    def learn_from(self, text: str) -> None:
        for pattern in _NAME_LINES:
            for found in pattern.finditer(text):
                self.learn(found.group(1))
        for neighbor in [*parse_lldp_neighbors(text).values(),
                         *parse_lldp_neighbors_summary(text).values()]:
            self.learn(neighbor.sysname)
        for value in _name_cells(text):
            self.learn(value)

    # -- pass 2: rewrite ----------------------------------------------------
    def rewrite(self, text: str) -> str:
        text = "\n".join(self._secrets(line) for line in text.split("\n"))
        for pattern in _MASK_LINES:
            text = pattern.sub(lambda m: self._mask_group(m, "x"), text)
        text = self.replace_names(text)
        text = _IPV4.sub(self._ip_sub, text)
        text = _MAC_COLON.sub(self._mac_colon, text)
        return _MAC_DOTTED.sub(self._mac_dotted, text)

    def _mask_group(self, m: re.Match[str], fill: str) -> str:
        start, end = m.span(1) if m.lastindex else m.span()
        whole = m.group(0)
        offset = m.start()
        self.summary.masked += 1
        return (whole[:start - offset]
                + re.sub(r"\S", fill, whole[start - offset:end - offset])
                + whole[end - offset:])

    def _secrets(self, line: str) -> str:
        if not _SECRET_LINE.match(line):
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
            r"(?<![\w-])(" + "|".join(re.escape(n) for n in names) + r")(?![\w-])",
            re.IGNORECASE)
        by_lower = {n.lower(): n for n in names}

        def sub(m: re.Match[str]) -> str:
            found = m.group(1)
            self.summary.names.add(by_lower.get(found.lower(), found))
            new = self.text(found.lower())
            # keep the case pattern of this occurrence
            return "".join(c.upper() if o.isupper() else c for c, o in zip(new, found, strict=True))

        return pattern.sub(sub, text)

    def _ip_sub(self, m: re.Match[str]) -> str:
        octets = m.groups()
        if all(o in _MASK_OCTETS for o in octets) \
                or _VERSION_BEFORE.search(m.string[max(0, m.start() - 30):m.start()]) \
                or m.string[m.end():m.end() + 1] == ")":
            return m.group(0)
        if any(int(o) > MAX_OCTET for o in octets):     # not an address at all
            return m.group(0)
        self.summary.ips += 1
        return self.ip(octets)

    def _mac_colon(self, m: re.Match[str]) -> str:
        self.summary.macs += 1
        return m.group(1) + self.hexpart(m.group(3), m.group(1))

    def _mac_dotted(self, m: re.Match[str]) -> str:
        self.summary.macs += 1
        return m.group(1) + self.hexpart(m.group(2), m.group(1))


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
    values = []
    for header, rows in _header_rows(text.splitlines()):
        words = [(m.start(), m.group()) for m in re.finditer(r"\S+", header)]
        for label in _NAME_COLUMNS:
            found = re.search(r"(?<!\S)" + r"\s+".join(map(re.escape, label.split()))
                              + r"(?!\S)", header, re.IGNORECASE)
            if not found:
                continue
            start = found.start()
            end = next((s for s, _ in words if s >= found.end()), None)
            for row in rows:
                stop = end
                # a value longer than its column runs on to the next space
                while stop is not None and stop < len(row) and not row[stop].isspace() \
                        and not row[stop - 1].isspace():
                    stop += 1
                values.append(row[start:stop].strip())
    return values


def anonymize_tree(src: Path, dst: Path, key: bytes | None = None) -> Summary:
    """Copy `src` to `dst` with every text file anonymised. `dst` must not
    exist: an anonymised copy never overwrites anything."""
    if not src.is_dir():
        raise ValueError(f"{src} is not a folder")
    if dst.exists():
        raise ValueError(f"{dst} exists - pick a new folder for the anonymised copy")
    anon = Anonymizer(key)
    files = sorted(p for p in src.rglob("*") if p.is_file())
    texts: dict[Path, str] = {}
    for path in files:
        if path.suffix.lower() in TEXT_SUFFIXES:
            texts[path] = path.read_text(encoding="utf-8", errors="replace")
            anon.learn_from(texts[path])
    # folder names are device names
    for path in files:
        for part in path.relative_to(src).parts[:-1]:
            anon.learn(part)
    for path in files:
        relative = Path(*[anon.replace_names(part) for part in path.relative_to(src).parts])
        target = dst / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if path in texts:
            target.write_text(anon.rewrite(texts[path]), encoding="utf-8")
            anon.summary.files += 1
        else:
            shutil.copy2(path, target)
            anon.summary.skipped.append(str(path.relative_to(src)))
    return anon.summary


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="switch-migrator anonymize",
        description="Anonymise a folder of captured CLI output (a --save-raw "
                    "folder, a MAC snapshot, any folder of .txt captures) into a "
                    "new folder, keeping every replaced value's length.")
    parser.add_argument("source", type=Path, help="the folder to anonymise")
    parser.add_argument("target", type=Path, help="where the copy goes (must not exist)")
    args = parser.parse_args(argv)
    try:
        summary = anonymize_tree(args.source, args.target)
    except ValueError as exc:
        print(f"error: {exc}")
        return 2
    print(f"{summary.files} file(s) anonymised into {args.target}")
    print(f"  {len(summary.names)} name(s), {summary.ips} IPv4 address(es), "
          f"{summary.macs} MAC address(es), {summary.masked} secret/location value(s)")
    if summary.skipped:
        print(f"  copied unchanged (not text): {', '.join(summary.skipped)}")
    print("Best effort: skim the result for names in free text before sending it.")
    return 0
