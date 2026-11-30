"""VOSS -> VOSS running-config extraction (slice 1)."""

import shutil
from pathlib import Path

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
