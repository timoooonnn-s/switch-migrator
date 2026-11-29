"""Anonymising captures so they can leave the building (anonymize.py)."""

import shutil
from pathlib import Path

import pytest

from captures import capture_set
from switch_migrator import cli
from switch_migrator.anonymize import Anonymizer, anonymize_tree
from switch_migrator.collectors.switch import Reads, collect_switch
from switch_migrator.config import Config, SshSettings, SwitchTarget
from switch_migrator.connection import OfflineRunner
from switch_migrator.models import Platform

FIXTURES = Path(__file__).parent / "fixtures"
KEY = b"k" * 32


def _cfg() -> Config:
    return Config(dvr_controllers=[], core_switch_patterns=["core-*", "dvr-*"],
                  isid_offsets=[2500000], isid_explicit={}, excluded_vlans={1},
                  ssh=SshSettings())


def _raw(tmp_path: Path, fixture: str, device: str) -> Path:
    head, _, inner = fixture.partition("/")      # e.g. "voss_prod/gx-11-s72-p1"
    source = capture_set(head)
    raw = tmp_path / "raw"
    shutil.copytree(source / inner if inner else source, raw / device)
    return raw


@pytest.mark.parametrize("fixture", ["voss", "voss_94", "ers", "voss_prod/gx-11-s72-p1"])
def test_every_line_keeps_its_length(tmp_path: Path, fixture: str) -> None:
    """Several tables are read by column position: a substitute one character
    shorter shifts every column after it, and the capture stops testing what
    it was taken to test."""
    raw = _raw(tmp_path, fixture, "gx-11-s72-p1")
    out = tmp_path / "anon"
    anonymize_tree(raw, out, KEY)
    (device,) = list(out.iterdir())
    for original in sorted((raw / "gx-11-s72-p1").glob("*.txt")):
        before = original.read_text().split("\n")
        after = (device / original.name).read_text().split("\n")
        assert [len(x) for x in before] == [len(x) for x in after], original.name


def test_names_addresses_and_secrets_are_gone(tmp_path: Path) -> None:
    raw = _raw(tmp_path, "ers", "old-acc-01")
    out = tmp_path / "anon"
    summary = anonymize_tree(raw, out, KEY)
    text = "".join(p.read_text() for p in out.rglob("*.txt"))

    for secret in ("old-acc-01", "srv-esx-01", "topsecret", "10.0.0.9", "ers-access-01"):
        assert secret not in text
    assert "old-acc-01" in summary.names
    assert not (out / "old-acc-01").exists()          # the folder is renamed too
    # what the parsers and the rules need survives
    assert "vlan members 695 7-8,49-50" in text
    assert "SW:v7.6.9.012" in text                    # a release is not an address
    assert "core-uplink" in text or "core-" in text   # role words stay


def test_the_same_name_maps_the_same_everywhere(tmp_path: Path) -> None:
    """An LLDP neighbour must still match the other switch's own sysname, and
    a name a table cut short must still match the full one."""
    anon = Anonymizer(KEY)
    full = anon.text("dc1-servers-production-backend")
    assert anon.text("dc1-servers-production-backend") == full
    assert full.startswith(anon.text("dc1-servers-prod"))
    assert len(full) == len("dc1-servers-production-backend")
    assert anon.text("vist-peer").startswith("vist-")


def test_a_letter_outside_ascii_is_replaced_too() -> None:
    """An 'ü' left standing is a distinguishing mark of the real name, which is
    the one thing this is for. One character for one, so the widths hold."""
    anon = Anonymizer(KEY)
    for name in ("Buero-Switch-Koeln", "B\u00fcro-Switch-K\u00f6ln", "srv-m\u00fcnchen-01"):
        out = anon.text(name)
        assert len(out) == len(name)
        assert out.isascii()
        assert out != name
    # the name only has to survive as a name: same shape, same separators
    assert anon.text("srv-m\u00fcnchen-01").count("-") == 2


def test_a_mac_keeps_its_vendor_and_an_address_its_subnet() -> None:
    anon = Anonymizer(KEY)
    out = anon.rewrite("mac 0c:52:cf:92:00:81 sysid 0c52.cf92.0084 "
                       "ip 10.99.0.12 and 10.99.0.13 mask 255.255.255.0\n")
    words = out.split()
    assert words[1].startswith("0c:52:cf:")
    assert words[1] != "0c:52:cf:92:00:81"
    assert words[3].startswith("0c52.cf")
    assert words[3] != "0c52.cf92.0084"
    assert words[5].split(".")[:3] == words[7].split(".")[:3]
    assert words[5] != "10.99.0.12"
    assert words[9] == "255.255.255.0"


def test_an_anonymised_capture_reads_like_the_original(tmp_path: Path) -> None:
    """The point of the exercise: the structure the parsers are tested on - ports,
    VLANs, I-SIDs, MLTs, which MLT is the IST - is exactly what it was."""
    def audit(raw: Path, name: str, platform: str):
        return collect_switch(SwitchTarget(name, name, Platform(platform)),
                              OfflineRunner(name, raw), _cfg(),
                              Reads(config=True, macs=True))

    for fixture, platform in (("voss", "voss"), ("ers", "ers")):
        raw = _raw(tmp_path / fixture, fixture, "gx-11-s72-p1")
        out = tmp_path / fixture / "anon"
        anonymize_tree(raw, out, KEY)
        (device,) = [p.name for p in out.iterdir()]
        before, after = audit(raw, "gx-11-s72-p1", platform), audit(out, device, platform)

        assert [p.port for p in after.ports] == [p.port for p in before.ports]
        assert [(v.vlan_id, v.isid) for v in after.vlans] == \
            [(v.vlan_id, v.isid) for v in before.vlans]
        assert [(m.mlt_id, m.members, m.is_ist) for m in after.mlts] == \
            [(m.mlt_id, m.members, m.is_ist) for m in before.mlts]
        assert [p.is_uplink for p in after.ports] == [p.is_uplink for p in before.ports]
        assert [len(p.bindings) for p in after.ports] == \
            [len(p.bindings) for p in before.ports]


def test_the_copy_never_overwrites_anything(tmp_path: Path) -> None:
    raw = _raw(tmp_path, "ers", "old-acc-01")
    (tmp_path / "taken").mkdir()
    with pytest.raises(ValueError, match="exists"):
        anonymize_tree(raw, tmp_path / "taken")


def test_the_verb_runs_without_config_or_credentials(tmp_path: Path, capsys) -> None:
    raw = _raw(tmp_path, "ers", "old-acc-01")
    assert cli.main(["anonymize", str(raw), str(tmp_path / "out")]) == 0
    assert "anonymised" in capsys.readouterr().out
