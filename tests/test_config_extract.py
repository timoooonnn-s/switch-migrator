"""VOSS -> VOSS running-config extraction (slice 1)."""

import re
import shutil
from pathlib import Path

import pytest

from captures import capture_set
from switch_migrator.cli import main
from switch_migrator.config_extract import (
    _norm,
    extract_voss_config,
    split_sections,
)

FIXTURES = Path(__file__).parent / "fixtures"


FIXTURE_ZTP_OWNED = 3     # lines of the VOSS fixture's config that ZTP owns


def _cfg() -> str:
    return (FIXTURES / "voss" / "show_running_config.txt").read_text()


def test_split_sections_finds_banner_sections():
    names = {_norm(s.name) for s in split_sections(_cfg()) if s.name}
    assert "VLAN CONFIGURATION" in names
    assert "I-SID CONFIGURATION" in names
    assert "PORT CONFIGURATION - PHASE II" in names
    # the device header lines (# box type ...) are NOT a banner section
    assert "BOX TYPE" not in names


def test_extract_keeps_only_l2_service_sections():
    res = extract_voss_config(_cfg(), device_name="old-leaf-01")
    assert set(res.kept) == {
        "MLT CONFIGURATION", "VLAN CONFIGURATION", "MLT INTERFACE CONFIGURATION",
        "PORT CONFIGURATION - PHASE I", "PORT CONFIGURATION - PHASE II",
        "I-SID CONFIGURATION",
    }
    body = res.text
    # kept content is present verbatim
    assert 'mlt 197 enable name "srv-lag"' in body
    assert 'vlan create 4051 name "BVLAN-1" type spbm-bvlan' in body
    assert "i-sid 2500695 elan" in body
    assert "c-vid 695 port 1/4" in body
    assert "flex-uni enable" in body


def test_extract_drops_all_secrets_and_identity():
    res = extract_voss_config(_cfg(), device_name="old-leaf-01")
    # check the kept config BODY (everything after the comment header) - concrete
    # config lines/values, so the header's own explanatory text can't false-match
    body = "\n".join(line for line in res.text.splitlines() if not line.startswith("#"))
    for leak in ("supersecret", "secretuser", "f.30.42", "00bb.0000.0000",
                 'prompt "leaf-01"', "password hash sha1", "boot config flags",
                 "snmp-server", "radius server host"):
        assert leak not in body, f"leaked into kept config: {leak!r}"


def test_router_vlan_sections_are_not_mistaken_for_vlan_config():
    # 'OSPF VLAN CONFIGURATION' contains the word VLAN but must NOT be kept
    res = extract_voss_config(_cfg())
    assert "OSPF VLAN CONFIGURATION" not in res.kept
    assert "router ospf" not in res.text


def test_uplink_ports_are_annotated_access_ports_are_not():
    res = extract_voss_config(_cfg())
    lines = res.text.splitlines()
    # the IS-IS uplink 2/1 gets a REVIEW line immediately before its block
    idx = next(i for i, line in enumerate(lines)
               if line.strip() == "interface GigabitEthernet 2/1")
    assert "[REVIEW] fabric uplink" in lines[idx - 1]
    # the access port 1/4 (flex-uni, no isis) is NOT annotated
    access = [i for i, line in enumerate(lines)
              if line.strip() == "interface GigabitEthernet 1/4"]
    for i in access:
        assert "[REVIEW]" not in lines[i - 1]


def test_header_lists_omitted_sections_with_content():
    res = extract_voss_config(_cfg(), device_name="old-leaf-01")
    # sections that were present WITH content and dropped are listed for the human
    assert "RADIUS CONFIGURATION" in res.omitted_with_content
    assert "ISIS SPBM CONFIGURATION" in res.omitted_with_content
    # empty dropped sections (TACACS here) are not noise in the list
    assert "TACACS CONFIGURATION" not in res.omitted_with_content
    assert "Source box    : VSP-7254XSQ (VOSS 8.10.9.0)" in res.text
    assert "old-leaf-01" in res.text


def test_cli_extract_config_end_to_end(tmp_path):
    # --extract-config in --no-fabric offline mode writes a per-switch .cfg

    raw = tmp_path / "raw"
    shutil.copytree(FIXTURES / "voss", raw / "leaf-01")
    (tmp_path / "config.yaml").write_text("{}\n")
    out = tmp_path / "out"
    rc = main([
        "-c", str(tmp_path / "config.yaml"), "--no-fabric", "--offline", str(raw),
        "-s", "leaf-01:voss", "-o", str(out), "--no-excel", "--extract-config",
    ])
    assert rc == 0
    cfg = out / "config" / "old-1to1" / "leaf-01.cfg"
    assert cfg.is_file()
    text = cfg.read_text()
    assert "i-sid 2500695 elan" in text                 # kept service config
    assert "[REVIEW] fabric uplink" in text             # uplink annotated
    assert "supersecret" not in text                    # secret dropped


def test_what_ztp_owns_is_left_out_and_named():
    """Council review FA1: the B-VLANs exist on a ZTP'd switch already, and
    taking VLAN 1 off '1/1-1/48,2/1-2/6' names the OLD chassis's ports."""


    text = (Path(__file__).parent / "fixtures" / "voss" / "show_running_config.txt"
            ).read_text()
    res = extract_voss_config(text, device_name="old-agg-01")
    body = [line for line in res.text.splitlines() if not line.startswith("#")]
    assert not any("spbm-bvlan" in line or line.startswith("vlan members remove 1 ")
                   for line in body)
    assert len(res.ztp_owned) == FIXTURE_ZTP_OWNED
    assert "#   - vlan create 4051 name \"BVLAN-1\" type spbm-bvlan" in res.text
    assert "Port numbers are the OLD switch's" in res.text



def test_the_1to1_extract_and_the_planned_config_never_share_a_folder(tmp_path):
    """`--extract-config --plan` writes two configs per migration and two
    I-SID decision worksheets, which can answer the same VLAN differently.
    They used to land in one folder as `config/leaf-01.cfg` (OLD port numbers)
    and `config/new/new-01.cfg` (planned), with nothing but a comment line in
    the header between the engineer and pasting old port numbers onto a new
    switch - and that margin is thinnest on the second night, when the folder
    is already familiar.
    """
    raw = tmp_path / "raw"
    shutil.copytree(FIXTURES / "voss", raw / "leaf-01")
    (tmp_path / "config.yaml").write_text("{}\n")
    out = tmp_path / "out"
    # exit 1 = findings in the report, which this fixture has (no fabric read);
    # 2 would be a refusal to run, and that is what would fail this test
    assert main([
        "-c", str(tmp_path / "config.yaml"), "--no-fabric", "--offline", str(raw),
        "-s", "leaf-01:voss", "-o", str(out), "--no-excel", "--extract-config",
        "--migration-sheets", "--plan", "--new-switch", "new-01",
        "--new-ports", "28", "--new-uplinks", "4",
    ]) in (0, 1)

    one_to_one = sorted(p.name for p in (out / "config" / "old-1to1").iterdir())
    planned = sorted(p.name for p in (out / "config" / "new").iterdir())
    assert one_to_one, one_to_one
    assert planned, planned
    # no .cfg loose in config/ any more, so nothing is ambiguous by location
    assert not list((out / "config").glob("*.cfg"))
    # and the folder name is in the file, not only in the path
    text = (out / "config" / "old-1to1" / "leaf-01.cfg").read_text()
    assert "config/old-1to1/" in text
    assert "OLD switch's" in text


# --- the audit of the file's own claim (D46) -----------------------------------

VOSS_CAPTURES = sorted(
    p for p in FIXTURES.rglob("*")
    if p.is_file() and p.suffix in (".txt", ".cfg")
    and "running_config" in p.name
    and "PORT CONFIGURATION - PHASE I" in p.read_text(errors="replace"))

# What the header promises is absent. Each is a statement, anchored, because
# the words appear in settings that are not the thing: `lldp tx-tlv sys-name`
# advertises the name rather than setting it, `no eapol radius-dynamic-server
# enable` turns a feature off and names no server, and `ip irdp address
# 255.255.255.255` is a timer default.
FORBIDDEN = [
    re.compile(r"^\s*snmp-server\b", re.IGNORECASE),
    re.compile(r"^\s*(?:radius|tacacs)\s+server\b", re.IGNORECASE),
    re.compile(r"^\s*(?:password|username|cli password)\b", re.IGNORECASE),
    re.compile(r"^\s*(?:ssh|web-server|ntp|logging|syslog)\b", re.IGNORECASE),
    re.compile(r"^\s*boot config\b", re.IGNORECASE),
    re.compile(r"^\s*(?:prompt|sys-name|snmp-server name)\b", re.IGNORECASE),
    re.compile(r"^\s*spbm\s+\d+\s+(?:nick-name|b-vid)\b", re.IGNORECASE),
    re.compile(r"^\s*(?:manual-area|system-id)\b", re.IGNORECASE),
    re.compile(r"^\s*(?:ip|ipv6)\s+address\b", re.IGNORECASE),
    re.compile(r"^\s*interface\s+mgmtEthernet\b", re.IGNORECASE),
]
# addresses that are not an address of anything
NOT_AN_ADDRESS = {"255.255.255.255", "0.0.0.0", "00:00:00:00:00:00"}
# ...and the 802.1 reserved group range, which a default config prints as the
# VLACP function MAC (`funcmac-addr 01:80:c2:00:11:00`) and for MACsec: a
# protocol constant, the same on every switch ever made
RESERVED_GROUP = "01:80:c2:"
_IPV4 = re.compile(r"(?<![\w.:])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])")
_MAC = re.compile(r"\b(?:[0-9a-f]{2}:){5}[0-9a-f]{2}\b", re.IGNORECASE)


def _body(text: str) -> list[str]:
    """The config lines - the header is comments, and it quotes what it left
    out, so scanning it would report the very lines that were dropped."""
    return [ln for ln in text.splitlines() if not ln.strip().startswith("#")]


@pytest.mark.parametrize("capture", VOSS_CAPTURES, ids=lambda p: p.name[:40])
def test_the_extract_carries_no_secret_and_no_address(capture: Path) -> None:
    """The claim in the header, as a test over every VOSS capture here - the
    5257-line verbose one included, which is where the audit found the hole.

    It is a claim about the mechanism: only eight sections are kept, so nothing
    sensitive is supposed to be able to appear. Two things could, and that is
    the difference between this test and the prose it replaces (D46).
    """
    result = extract_voss_config(capture.read_text(errors="replace"), "node-a")

    for line in _body(result.text):
        for pattern in FORBIDDEN:
            assert not pattern.match(line), f"{capture.name}: {line.strip()}"
        for found in (*_IPV4.finditer(line), *_MAC.finditer(line)):
            value = found.group(0).lower()
            assert value in NOT_AN_ADDRESS or value.startswith(RESERVED_GROUP), \
                f"{capture.name}: {line.strip()}"


def test_the_management_interface_is_dropped_and_listed() -> None:
    """VOSS prints `interface mgmtEthernet mgmt` inside PORT CONFIGURATION -
    PHASE II, a KEPT section. The old claim said mgmt/OOB "live in sections we
    never emit"; it does not, and on a box with an OOB address this file would
    have carried it. The lab box has none configured, which is why the capture
    shows the placement rather than a leak."""
    lab = capture_set("voss_94_lab3")      # a skip, not a crash, in a bundle
    source = (lab / "r4_node-b_show_running_config_verbose.txt").read_text()
    assert "interface mgmtEthernet mgmt" in source, "the fixture changed"

    result = extract_voss_config(source, "node-b")

    assert not any("mgmtEthernet" in line for line in _body(result.text))
    # the whole block, not just its first line - the settings inside it would
    # otherwise land under whatever interface came before
    assert [line.strip() for line in result.never] == [
        "interface mgmtEthernet mgmt", "auto-negotiate", "no shutdown", "exit"]
    # and the reader is told, once, which is the point of dropping by name
    assert "#   - interface mgmtEthernet mgmt" in result.text
    assert "#   - auto-negotiate" not in result.text


def test_an_addressed_vlan_interface_leaves_its_address_behind() -> None:
    """The other section that is kept and can hold an address. No capture here
    has one - a flex-UNI leaf is L2 - so this is the hand-written case, which
    is how a hole gets closed before a capture proves it."""
    running = ("#\n# VLAN CONFIGURATION\n#\n"
               'vlan create 40 name "servers" type port-mstprstp 0\n'
               "interface Vlan 40\n"
               "ip address 10.20.30.1 255.255.255.0\n"
               "ip dhcp-relay\n"
               "exit\n")

    result = extract_voss_config(running, "leaf-a")

    assert "10.20.30.1" not in "\n".join(_body(result.text))
    assert [line.strip() for line in result.never] == [
        "ip address 10.20.30.1 255.255.255.0"]
    # the interface and the rest of its block stay: an addressless `interface
    # Vlan 40` is still the VLAN's own config, and dropping the block would
    # take `ip dhcp-relay` with it
    assert "interface Vlan 40" in result.text
    assert "ip dhcp-relay" in result.text


def test_the_extract_says_it_is_not_anonymised_and_keeps_the_names() -> None:
    """The half of the claim that was false. The file keeps the switch's name
    in its header and every port, MLT, VLAN and I-SID name in its body - which
    is what makes it worth reading, and what makes it a file that names
    servers, neighbouring switches and rooms. It is pinned together with the
    warning so the two cannot drift apart again: whoever deletes the sentence
    has to delete the names."""
    result = extract_voss_config(_cfg(), "gx-11-s72-p1")
    body = "\n".join(_body(result.text))

    assert 'name "core-s74-w5"' in body        # a port named after a NEIGHBOUR
    assert 'mlt 197 enable name "srv-lag"' in body
    assert "# Source switch : gx-11-s72-p1" in result.text

    assert "NOT ANONYMISED" in result.text
    assert "switch-migrator anonymize" in result.text
