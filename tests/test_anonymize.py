"""Anonymising captures so they can leave the building (anonymize.py)."""

import json
import shutil
from pathlib import Path

import pytest

from captures import capture_set
from switch_migrator import anonymize, cli, identifiers, paste_log, snapshot
from switch_migrator.anonymize import (
    Anonymizer,
    Summary,
    _name_cells,
    anonymize_tree,
)
from switch_migrator.collectors.switch import Reads, collect_switch
from switch_migrator.config import Config, SshSettings, SwitchTarget
from switch_migrator.connection import OfflineRunner
from switch_migrator.identifiers import Finding
from switch_migrator.models import FabricState, Platform, SwitchAudit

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


def _shape(audit) -> dict[str, object]:
    """Everything a migration is planned from, as the collectors read it."""
    return {
        "ports": [p.port for p in audit.ports],
        "vlans": [(v.vlan_id, v.isid) for v in audit.vlans],
        "mlts": [(m.mlt_id, m.members, m.is_ist) for m in audit.mlts],
        "uplinks": [p.is_uplink for p in audit.ports],
        "bindings": [len(p.bindings) for p in audit.ports],
        "usage": [p.usage for p in audit.ports],
        "macs": [len(p.macs) for p in audit.ports],
        "media": [p.media for p in audit.ports],
    }


@pytest.mark.parametrize(("fixture", "platform"), [
    ("voss", "voss"), ("ers", "ers"), ("voss_94", "voss"),
    ("voss_prod/gx-11-s72-p1", "voss"),
])
def test_an_anonymised_capture_reads_like_the_original(
        tmp_path: Path, fixture: str, platform: str) -> None:
    """The point of the exercise: the structure the parsers are tested on -
    ports, VLANs, I-SIDs, MLTs, which MLT is the IST, which port is an uplink,
    what is plugged in - is exactly what it was. The production set is in here
    because that is the one the capture requests actually ask for."""
    def audit(raw: Path, name: str):
        return collect_switch(SwitchTarget(name, name, Platform(platform)),
                              OfflineRunner(name, raw), _cfg(),
                              Reads(config=True, macs=True))

    raw = _raw(tmp_path, fixture, "gx-11-s72-p1")
    out = tmp_path / "anon"
    anonymize_tree(raw, out, KEY)
    (device,) = [p.name for p in out.iterdir()]
    assert device != "gx-11-s72-p1"
    assert _shape(audit(out, device)) == _shape(audit(raw, "gx-11-s72-p1"))


def test_the_copy_never_overwrites_anything(tmp_path: Path) -> None:
    raw = _raw(tmp_path, "ers", "old-acc-01")
    (tmp_path / "taken").mkdir()
    with pytest.raises(ValueError, match="exists"):
        anonymize_tree(raw, tmp_path / "taken")


def test_the_verb_runs_without_config_or_credentials(tmp_path: Path, capsys) -> None:
    raw = _raw(tmp_path, "ers", "old-acc-01")
    assert cli.main(["anonymize", str(raw), str(tmp_path / "out")]) == 0
    assert "anonymised" in capsys.readouterr().out


# --------------------------------------------------------------------------
# nothing reaches the copy without going through the anonymiser
# --------------------------------------------------------------------------

def test_a_file_the_suffix_list_never_knew_is_still_anonymised(tmp_path: Path) -> None:
    """The suffix list was the hole: `.md`, `.out`, `.conf` or no suffix at all
    meant 'copy it as it is', and a file nobody looked at landed in the folder
    that leaves the building. Seven of this repo's own lab transcripts went
    through that branch with every address and MAC intact."""
    raw = tmp_path / "raw"
    (raw / "gx-11-s72-p1").mkdir(parents=True)
    for name in ("notes.md", "session.out", "capture"):
        (raw / "gx-11-s72-p1" / name).write_text(
            "gx-11-s72-p1 at 10.44.7.9, uplink to core-01\n")
    out = tmp_path / "anon"
    summary = anonymize_tree(raw, out, KEY)

    assert summary.files == 3
    assert summary.not_text == []
    written = sorted(p.name for p in out.rglob("*") if p.is_file())
    assert written == ["capture", "notes.md", "session.out"]
    text = "".join(p.read_text() for p in out.rglob("*") if p.is_file())
    assert "gx-11-s72-p1" not in text
    assert "10.44.7.9" not in text
    assert "core-" in text                      # the role word still says uplink


def test_a_file_that_is_not_text_is_left_behind_and_named(tmp_path: Path) -> None:
    """An .xlsx plan carries every real name in the migration and no pattern
    here can touch it, so it is NOT copied. Being told about it is the point:
    it used to be copied verbatim and counted as 'skipped'."""
    raw = tmp_path / "raw"
    (raw / "gx-11-s72-p1").mkdir(parents=True)
    (raw / "gx-11-s72-p1" / "plan.xlsx").write_bytes(b"PK\x03\x04\x00\x00gx-11-s72-p1")
    (raw / "gx-11-s72-p1" / "show_mlt.txt").write_text("gx-11-s72-p1\n")
    out = tmp_path / "anon"
    summary = anonymize_tree(raw, out, KEY)

    assert summary.files == 1
    assert [Path(p).name for p in summary.not_text] == ["plan.xlsx"]
    assert not list(out.rglob("*.xlsx"))
    # and the review list says so, under the name the reader will see
    review = summary.review_file
    assert review is not None
    assert "plan.xlsx" in review.read_text()


@pytest.mark.parametrize("fixture", ["voss", "ers", "voss_94", "voss_prod"])
def test_every_file_is_either_anonymised_or_named(tmp_path: Path, fixture: str) -> None:
    """The invariant the whole thing rests on: a file is rewritten, or it is
    reported - never quietly carried across."""
    raw = _raw(tmp_path, fixture, "gx-11-s72-p1")
    summary = anonymize_tree(raw, tmp_path / "anon", KEY)
    source = [p for p in raw.rglob("*") if p.is_file()]
    assert summary.files + len(summary.not_text) == len(source)
    assert summary.files > 0


def test_the_device_name_in_a_file_name_is_replaced_too(tmp_path: Path) -> None:
    """`fe-01_show_running_config.txt` is how a capture saved by hand is named -
    and the one separator that matters here is `_`, which a `\\w` boundary
    counts as part of the word. The folder was renamed and the file was not."""
    raw = tmp_path / "raw"
    (raw / "gx-11-s72-p1").mkdir(parents=True)
    (raw / "gx-11-s72-p1" / "gx-11-s72-p1_show_mlt.txt").write_text(
        "\tSysName      : gx-11-s72-p1\n")
    out = tmp_path / "anon"
    summary = anonymize_tree(raw, out, KEY)

    paths = [str(p.relative_to(out)) for p in out.rglob("*") if p.is_file()]
    assert "gx-11-s72-p1" not in " ".join(paths)
    assert paths[0].endswith("_show_mlt.txt")           # the command still reads
    assert summary.clean


def test_the_copy_is_read_back_and_a_survivor_is_a_leak() -> None:
    """A value this run replaced somewhere and left standing somewhere else is
    not a judgement call - it is a hole in these patterns, and the run says so
    instead of printing a cheerful summary."""
    anon = Anonymizer(KEY)
    anon.replaced.update({"gx-11-s72-p1", "10.44.7.9"})
    line = "peer gx-11-s72-p1 at 10.44.7.9\nok\n"
    found = anon.leaks({"dev/show_mlt.txt": (line, line)})
    assert [(f.token, f.line) for f in found] == [("gx-11-s72-p1", 1), ("10.44.7.9", 1)]
    assert found[0].where() == "dev/show_mlt.txt:1"


def test_a_substitute_that_spells_another_real_value_is_not_a_leak() -> None:
    """The check asks "is this value still WHERE IT WAS", not "is it anywhere".

    The difference is not academic. The key is random unless one is given, so
    a substitute occasionally spells some other original by chance - and the
    first version of this check called that a leak and told the user not to
    send the folder. It fired on about one run in three of the ERS capture set.
    """
    anon = Anonymizer(KEY)
    anon.replaced.add("10.44.7.9")
    before = "neighbour at 192.168.4.1\n"
    after = "neighbour at 10.44.7.9\n"       # the substitute landed on a real value
    assert anon.leaks({"dev/show_lldp.txt": (before, after)}) == []


def test_a_clean_run_says_so_and_a_leaking_one_does_not(tmp_path: Path) -> None:
    raw = _raw(tmp_path, "voss", "gx-11-s72-p1")
    summary = anonymize_tree(raw, tmp_path / "anon", KEY)
    assert summary.clean
    assert summary.leaks == []
    summary.leaks.append(Finding("leak", "x", "y", 1))
    assert not summary.clean


# --------------------------------------------------------------------------
# one value, one answer
# --------------------------------------------------------------------------

def test_a_software_version_is_not_an_address_anywhere_in_the_run(tmp_path: Path) -> None:
    """`9.4.0.0` is four numbers with dots between them. Read line by line it is
    a version under `software version :` and an address in a sentence, and the
    folder came out with both answers to the same value. The decision is taken
    once for the whole run: seen as a version anywhere, it is one everywhere.
    """
    raw = tmp_path / "raw"
    (raw / "fe-01").mkdir(parents=True)
    (raw / "fe-01" / "show_sys_info.txt").write_text(
        "\tSysDescr     : 5520-24T-FabricEngine (9.4.0.0)\n"
        "# software version     : 9.4.0.0\n")
    (raw / "fe-01" / "notes.md").write_text(
        "fe-04 (5520-24T-FabricEngine 9.4.0.0, lab) and build 8.10.9.0 before\n")
    out = tmp_path / "anon"
    summary = anonymize_tree(raw, out, KEY)

    text = "".join(p.read_text() for p in out.rglob("*") if p.is_file())
    assert text.count("9.4.0.0") == 3
    assert "8.10.9.0" in text
    assert summary.clean
    # and the run says which values it decided were versions
    review = summary.review_file
    assert review is not None
    assert "kept as software versions" in review.read_text()
    assert "9.4.0.0" in review.read_text()


def test_an_isis_system_id_loses_its_host_and_keeps_its_selector() -> None:
    """SPBM log lines and `show isis` print the system id as the base MAC plus
    a selector byte - `0c03.5436.0084.00`. The trailing `.00` put the whole
    thing outside the MAC pattern, so every one of them came through."""
    anon = Anonymizer(KEY)
    out = anon.rewrite("ISIS node 0c03.5436.0084.00 (node-a) l1-metric 666\n")
    (token,) = [w for w in out.split() if w.count(".") == 3]
    assert token.startswith("0c03.54")          # the vendor part stays
    assert token.endswith(".00")                # so does the selector
    assert token != "0c03.5436.0084.00"
    assert len(token) == len("0c03.5436.0084.00")


def test_an_ipv6_address_is_replaced_and_the_empty_one_is_left(tmp_path: Path) -> None:
    src = ("ipv6 interface address 2001:db8:1::25/64\n"
           "fe80::21b:21ff:fe3a:1 neighbour\n"
           "           IPv6 Address  : 0:0:0:0:0:0:0:0\n")
    out = Anonymizer(KEY).rewrite(src)
    first, second, third = out.splitlines()
    assert "2001:db8:1::25" not in first
    assert first.endswith("/64")                       # the prefix length stays
    # same groups, same widths, same `::` - a reader still sees one subnet
    assert first.count(":") == "ipv6 interface address 2001:db8:1::25/64".count(":")
    assert second.startswith("fe80::")                 # link-local says 'link-local'
    assert second != "fe80::21b:21ff:fe3a:1 neighbour"
    assert third.endswith("0:0:0:0:0:0:0:0")           # 'this neighbour has none'
    assert [len(x) for x in out.split("\n")] == [len(x) for x in src.split("\n")]


def test_a_mail_address_is_masked_not_substituted(tmp_path: Path) -> None:
    """There is no shape in a mail address that any parser reads, and it names
    a person rather than a device."""
    anon = Anonymizer(KEY)
    out = anon.rewrite("# owner: noc-team@acme-ag.example\n")
    assert "noc-team" not in out
    assert "acme-ag" not in out
    assert out == "# owner: xxxxxxxx@xxxxxxx.xxxxxxx\n"


def test_a_running_config_banner_is_masked_in_both_spellings() -> None:
    """`banner` is one of the `_SECRET_LINE` keywords, so a banner in a
    running-config is masked whole on both platforms. The two production
    captures carry 20 such lines between them, every value 'x'.

    Pinned because the module docstring now CLAIMS this, and a claim about what
    the anonymiser handles is the kind that has to be checkable - the previous
    wording claimed the opposite and was believed for weeks.
    """
    anon = Anonymizer(KEY)
    out = anon.rewrite(
        'banner motd "Property of Acme Bank AG - unauthorised access prohibited"\n'
        'banner 1 "Acme Bank AG, Zurich"\n'
        "banner custom\n"
    )
    for leaked in ("Acme", "Zurich", "unauthorised"):
        assert leaked not in out, leaked
    assert out.splitlines()[2] == "banner custom"      # a keyword with no value


def test_a_banner_printed_at_login_is_not_masked_and_is_not_reported_either() -> None:
    """The other banner, and the gap the docstring now states plainly.

    Printed at login there is no keyword in front of it - it is prose between
    two rules of asterisks - so nothing substitutes it. The part worth pinning
    is the SECOND half: `identifiers.py` does not report it either, because it
    scans for identity-SHAPED text and a sentence has no shape. A line of the
    same banner with a colon in it IS reported, which is what made the old
    docstring's claim ("the review list is what makes that visible") look true.

    Latent, not live: no capture in this repository is a session log. This test
    exists so that the day somebody widens the review list, the thing that
    changes is this assertion and not a surprise. `--replace` is the answer
    until then.
    """
    anon = Anonymizer(KEY)
    printed = (
        "**************************************************\n"
        "  Property of Acme Bank AG - unauthorised access prohibited\n"
        "  Site contact: Jane Roe, +41 44 000 00 00\n"
        "**************************************************\n"
    )
    out = anon.rewrite(printed)
    assert "Property of Acme Bank AG" in out        # NOT masked - no keyword

    reported = " ".join(
        f.token for f in identifiers.scan({"session.log": (printed, out)}))
    assert "Property of Acme Bank AG" not in reported   # NOT reported either
    assert "Jane Roe" in reported                       # the colon line IS


def test_a_neighbours_port_description_is_masked_whole() -> None:
    """A port description is free text written on a device we do not own, and
    on a managed CPE it is a service record naming a THIRD PARTY - their
    company, their service id, their site. It sits under a label nothing
    learns, so it used to come through untouched while every structured field
    of the same LLDP block was substituted correctly, and it was not on the
    review list either: the read-back looks for the values that were learned
    (D49, real ERS capture 2026-12-14).

    Masked whole, which is a decision and not a free win: the other spelling of
    the same field, VOSS's `PortDescr`, carries the neighbour's MODEL and PORT
    and those go too. Nothing in either tool reads `port_description`.
    """
    anon = Anonymizer(KEY)
    out = anon.rewrite(
        "        PortDesc:  IfType[Customer:Branch] Customer[Acme Ltd] Site[ZRH6]\n"
        "                PortDescr: Extreme Networks 5520-24T - 1000BaseTX Port 1/1\n"
    )
    for leaked in ("Acme", "ZRH6", "Customer[", "5520-24T", "Port 1/1"):
        assert leaked not in out, leaked
    # the label stays, and so does every column position: a value one character
    # shorter would shift a fixed-width table (section 1 of docs/ANONYMIZING.md)
    assert out.splitlines()[0].startswith("        PortDesc:  x")
    assert [len(line) for line in out.splitlines()] == [72, 74]


def test_both_spellings_of_the_label_are_caught() -> None:
    """VOSS prints `PortDescr`, ERS/BOSS `PortDesc`, and the padding is the
    switch's: a pattern that assumed one spelling or one space would have left
    every neighbour of the other platform in clear."""
    anon = Anonymizer(KEY)
    for label in ("PortDesc", "PortDescr", "Port Desc", "portdescr"):
        out = anon.rewrite(f"  {label}:   Customer[Acme Ltd]\n")
        assert "Acme" not in out, label


# --------------------------------------------------------------------------
# the two things the person running it controls
# --------------------------------------------------------------------------

def test_a_key_file_makes_two_runs_agree(tmp_path: Path, capsys) -> None:
    """The configs go out today and the show output next week. With a random
    key each time, the same switch comes out under two different names and
    nothing in the second folder can be matched to the first."""
    key_file = tmp_path / "anon.key"
    first, second = tmp_path / "one", tmp_path / "two"
    for folder in (first, second):
        (folder / "gx-11-s72-p1").mkdir(parents=True)
    (first / "gx-11-s72-p1" / "a.txt").write_text("\tSysName      : gx-11-s72-p1\n")
    (second / "gx-11-s72-p1" / "b.txt").write_text("peer gx-11-s72-p1 is up\n")
    for folder, target in ((first, "out-1"), (second, "out-2")):
        assert cli.main(["anonymize", str(folder), str(tmp_path / target),
                         "--key-file", str(key_file)]) == 0
    capsys.readouterr()

    one = (tmp_path / "out-1").rglob("a.txt").__next__().read_text().split()[-1]
    two = (tmp_path / "out-2").rglob("b.txt").__next__().read_text().split()[1]
    assert one == two
    assert one != "gx-11-s72-p1"
    # the key is readable only by its owner: it maps the copy back
    assert key_file.stat().st_mode & 0o077 == 0


def test_a_word_the_person_names_is_replaced_whatever_it_looks_like(
        tmp_path: Path, capsys) -> None:
    """Nothing in a capture says that `AZ4` is a site code or that `Fabrikam` is
    a customer. The person running this knows, and the guards that stop ordinary
    words being rewritten are off for the words they name."""
    raw = tmp_path / "raw"
    (raw / "dev").mkdir(parents=True)
    (raw / "dev" / "banner.txt").write_text(
        "Welcome to Fabrikam AZ4 - unauthorised access prohibited\n")
    words = tmp_path / "words.txt"
    words.write_text("# our own\nFabrikam\nAZ4\n\n")
    assert cli.main(["anonymize", str(raw), str(tmp_path / "out"),
                     "--replace-file", str(words), "--replace", "unauthorised"]) == 0
    capsys.readouterr()

    out = (tmp_path / "out").rglob("banner.txt").__next__().read_text()
    for word in ("Fabrikam", "AZ4", "unauthorised"):
        assert word not in out
    assert len(out) == len("Welcome to Fabrikam AZ4 - unauthorised access prohibited\n")
    assert out.startswith("Welcome to ")


def test_one_file_can_be_anonymised_on_its_own(tmp_path: Path, capsys) -> None:
    """A running-config someone saved by hand is a file, not a folder."""
    src = tmp_path / "running-config.txt"
    src.write_text((FIXTURES / "voss" / "show_running_config.txt").read_text())
    dst = tmp_path / "running-config-anon.txt"
    assert cli.main(["anonymize", str(src), str(dst)]) == 0
    capsys.readouterr()

    text = dst.read_text()
    assert "supersecret" not in text
    assert "i-sid 2500695 elan" in text
    assert [len(x) for x in text.split("\n")] == \
        [len(x) for x in src.read_text().split("\n")]


def test_the_review_list_stays_outside_the_folder_that_leaves(tmp_path: Path) -> None:
    """It quotes the real capture - that is what makes it useful - so it must
    not be inside the thing you zip up and send."""
    raw = _raw(tmp_path, "voss", "gx-11-s72-p1")
    out = tmp_path / "anon"
    summary = anonymize_tree(raw, out, KEY)
    assert summary.review_file == tmp_path / "anon-review.txt"
    assert summary.review_file.is_file()
    assert not any(p.name.endswith("-review.txt") for p in out.rglob("*"))


def test_the_verb_refuses_to_say_it_went_well_when_it_did_not(
        tmp_path: Path, monkeypatch, capsys) -> None:
    """Exit 1, and a line that says what to do with the folder: not send it."""
    def leaking(*args: object, **kwargs: object) -> Summary:
        summary = Summary(files=1, review_file=tmp_path / "out-review.txt")
        summary.leaks = [Finding("leak", "gx-11-s72-p1", "dev/show_mlt.txt", 4)]
        return summary

    monkeypatch.setattr(anonymize, "anonymize_tree", leaking)
    (tmp_path / "raw").mkdir()
    assert cli.main(["anonymize", str(tmp_path / "raw"), str(tmp_path / "out")]) == 1
    assert "DO NOT SEND" in capsys.readouterr().out


def test_a_substitute_address_is_never_in_a_range_that_means_something_else() -> None:
    """Width has to hold, so a 3-digit octet stays 3 digits - but 224 reads as
    multicast and 127 as loopback, and whoever reads the copy would be chasing
    an address that never existed. The first octet picks from unicast only."""
    anon = Anonymizer(KEY)
    firsts = set()
    for a in range(100, 256):
        for b in (1, 17, 200):
            out = anon.rewrite(f"ip address {a}.{b}.0.7/24\n")
            firsts.add(int(out.split()[-1].split(".")[0]))
    assert firsts
    assert max(firsts) < 224                      # not multicast, not reserved
    assert 127 not in firsts                      # not loopback
    assert 0 not in firsts


@pytest.mark.parametrize("address", ["0.0.0.0", "127.0.0.1", "255.255.255.255",
                                     "224.0.0.5", "255.255.255.0"])
def test_an_address_that_names_no_host_is_left_alone(address: str) -> None:
    """A default route, a loopback, the OSPF multicast group and a netmask name
    nobody. A substitute for them is a lie the reader has to see through."""
    assert Anonymizer(KEY).rewrite(f"x {address} y") == f"x {address} y"


def test_a_substituted_mac_has_one_case_and_not_two() -> None:
    """A digit has no case to copy. Copying case per character turned
    `3A-4F-5E` into `c3-eC-b5`: a MAC that looks like a typo, which makes a
    reader doubt the capture instead of reading it."""
    anon = Anonymizer(KEY)
    upper = anon.rewrite("mac 00-1B-21-3A-4F-5E\n").split()[-1]
    lower = anon.rewrite("mac 0c:52:cf:92:00:81\n").split()[-1]
    assert upper == upper.upper()
    assert lower == lower.lower()
    assert upper.startswith("00-1B-21-")           # the vendor part is untouched
    assert lower.startswith("0c:52:cf:")


# --------------------------------------------------------------------------
# JSON: a snapshot says what a name is with a key, not with a label
# --------------------------------------------------------------------------

def _snapshot_of(fixture: str, tmp_path: Path) -> tuple[Path, SwitchAudit]:
    raw = _raw(tmp_path / "src", fixture, "gx-11-s72-p1")
    audit = collect_switch(SwitchTarget("gx-11-s72-p1", "gx-11-s72-p1", Platform.VOSS),
                           OfflineRunner("gx-11-s72-p1", raw), _cfg(),
                           Reads(config=True, macs=True))
    folder = tmp_path / "raw"
    folder.mkdir(parents=True)
    snapshot.save(folder / "snapshot-x.json", [audit], FabricState())
    return folder, audit


def test_a_snapshot_is_anonymised_and_still_loads(tmp_path: Path) -> None:
    """A snapshot is the whole collected state in one file, and it is the
    easiest thing to hand over - which is why it got anonymised by none of the
    line patterns. Every switch name, port name, VLAN name and LLDP neighbour
    came through, under a summary that said the file had been anonymised."""
    folder, before = _snapshot_of("voss", tmp_path)
    out = tmp_path / "anon"
    summary = anonymize_tree(folder, out, KEY)

    written = next(out.rglob("*.json"))
    assert "gx-11-s72-p1" not in written.read_text()
    assert summary.names                                  # it learned something
    after, _, _ = snapshot.load(written)
    (one,) = after
    assert one.name != "gx-11-s72-p1"
    # the names changed; everything a plan is built from did not
    assert _shape(one) == _shape(before)
    assert [p.lldp_neighbor for p in one.ports] != \
        [p.lldp_neighbor for p in before.ports]
    assert [bool(p.lldp_neighbor) for p in one.ports] == \
        [bool(p.lldp_neighbor) for p in before.ports]


def test_the_review_list_of_a_snapshot_is_not_the_whole_snapshot(
        tmp_path: Path) -> None:
    """In JSON every key and every value is in quotes, so the quoted-free-text
    detector reported 489 findings for one snapshot - a list nobody reads, and
    a list nobody reads is the same as no list."""
    folder, _ = _snapshot_of("voss", tmp_path)
    summary = anonymize_tree(folder, tmp_path / "anon", KEY)
    assert [f for f in summary.review if f.kind == "quoted"] == []
    assert len(summary.review) < LOOKABLE


LOOKABLE = 40


def test_the_login_in_a_path_is_a_name_too(tmp_path: Path) -> None:
    """A snapshot's `meta.config`, a manifest and a saved prompt all carry the
    path the run was started from, and on the work server that path starts
    with somebody's login."""
    raw = tmp_path / "raw"
    (raw / "dev").mkdir(parents=True)
    (raw / "dev" / "manifest.txt").write_text(
        'config: /home/tmueller/switches.yaml\nout: /home/tmueller/output\n')
    out = tmp_path / "anon"
    anonymize_tree(raw, out, KEY)

    text = next(out.rglob("manifest.txt")).read_text()
    assert "tmueller" not in text
    assert text.count("/home/") == 2            # the shape of the path is kept
    assert len(text.splitlines()[0]) == len("config: /home/tmueller/switches.yaml")


def test_a_misaligned_row_does_not_teach_it_a_name_made_of_two_columns() -> None:
    """`show mlt` prints NAME at column 14 of its header and column 10 of its
    rows. Sliced at the header's offsets, the cell read `SRV      access` - and
    once that was learned as a name, replacing it rewrote the row's TYPE column
    and `access` came out as a six-letter nonsense word. The capture then still
    looked right and parsed differently, which is the one thing this must never
    do.
    """
    header = "MLTID IFINDEX NAME      TYPE   ADMIN CURRENT    MEMBERS       IDS"
    rows = [
        "1   6144  vIST-MLT trunk   norm   norm     1/47-1/48         4000",
        "2   6145  MLT002.s.1/1/2 trunk   smlt   smlt     1/1,1/2      100",
        "10  6153  MLT-SRV      access  norm   norm     2/1/1             100",
    ]
    text = header + "\n" + "-" * 70 + "\n" + "\n".join(rows) + "\n"

    assert _name_cells(text) == ["vIST-MLT", "MLT002.s.1/1/2", "MLT-SRV"]

    anon = Anonymizer(KEY)
    anon.learn_from(text)
    out = anon.rewrite(text)
    for row in out.splitlines()[2:]:
        # the columns the parsers read are still the words the switch printed
        assert row.split()[3] in ("trunk", "access"), row
        assert row.split()[4:6] == ["norm", "norm"] or row.split()[4:6] == ["smlt", "smlt"]
    assert "MLT-SRV" not in out                      # the name itself is gone
    assert [len(x) for x in out.split("\n")] == [len(x) for x in text.split("\n")]


def test_a_name_with_spaces_in_an_aligned_table_is_still_learned_whole() -> None:
    """The reason the rule is not simply 'one word': a VLAN name may have
    spaces, and in a row that IS aligned its words end before the next column
    starts."""
    text = ("VLAN                 MSTP\n"
            "ID    NAME           TYPE         INST_ID\n"
            + "-" * 50 + "\n"
            "1     Two words name byPort       0\n")
    assert "Two words name" in _name_cells(text)


def test_a_replaced_character_is_never_the_one_it_replaced() -> None:
    """The rule behind every substitute here, and the thing that stops a real
    name surviving inside a longer one.

    A port named `to-core-01` and the switch `core-01` are both learned names.
    The longer one wins (names are matched longest-first) and is substituted as
    a unit; `core` is a KEEP_WORD, so only `t`, `o` and the two digits change -
    and when the digits landed on themselves, which happened for 0.9% of keys,
    the output read `mz-core-01` and the real switch name was in the copy.
    """
    for seed in range(200):
        anon = Anonymizer(bytes([seed % 256, seed // 256]) + b"\x00" * 30)
        out = anon.text("to-core-01")
        assert "core-01" not in out, out
        assert out.endswith(("0", "1", "2", "3", "4", "5", "6", "7", "8", "9"))
        for new, old in zip(out, "to-core-01", strict=True):
            if new.isalnum() and old.isalnum() and old not in "core":
                assert new.lower() != old.lower(), (out, old)


def test_no_octet_of_a_real_address_is_left_standing() -> None:
    anon = Anonymizer(KEY)
    for address in ("10.99.0.11", "172.16.4.7", "192.168.255.2", "9.4.1.7"):
        out = anon.rewrite(f"ip {address}\n").split()[1]
        assert out != address
        for new, old in zip(out.split("."), address.split("."), strict=True):
            assert new != old, (out, address)
            assert len(new) == len(old)


def test_the_host_half_of_a_mac_changes_in_every_digit() -> None:
    """Over many keys, not one: with a single key a digest differs from the
    original by luck, and a test that passes by luck pins nothing."""
    for seed in range(200):
        anon = Anonymizer(bytes([seed % 256, seed // 256]) + b"\x00" * 30)
        out = anon.rewrite("mac 0c:52:cf:92:00:81\n").split()[-1]
        assert out.startswith("0c:52:cf:")       # the vendor part is kept
        assert out != "0c:52:cf:92:00:81"
        for new, old in zip(out[9:], "92:00:81", strict=True):
            if new != ":":
                assert new != old, out


# --- a session log: the hostname is in the prompt and nowhere else -------------
#
# Found 2026-12-06, after `check-paste` made a session log a capture worth
# sending: a 326-line paste log went through here with the switch's name on 138
# lines, "1 file(s) anonymised" on the console and "Nothing identity-shaped came
# through unchanged" in the review list. The learner's prompt pattern knew the
# enable prompt (`fe-01:1#`) and not the config prompt, and every line of a
# pasted config session is in `(config)` or `(config-if)`.

_PROMPTS = [
    ("fe-01:1#show vlan basic", "fe-01"),
    ("gx-11-s72-p1:1(config)#mlt 401 enable name \"f11\"", "gx-11-s72-p1"),
    ("gx-11-s72-p1:1(config-if)#flex-uni enable", "gx-11-s72-p1"),
    ("sw-1:1(elan:2500695)#c-vid 695 port 1/18", "sw-1"),
    ("gx-11-s72-p1:1(config)#", "gx-11-s72-p1"),      # a bare prompt line
    ("switch-1>", "switch-1"),                        # BOSS, unprivileged
]


@pytest.mark.parametrize(("line", "host"), _PROMPTS, ids=[h for _, h in _PROMPTS])
def test_every_mode_of_a_prompt_teaches_the_switch_s_name(line: str, host: str) -> None:
    anon = Anonymizer(KEY)
    anon.learn_from(line)

    assert host in anon.names, f"{line!r} taught nothing"


def test_a_pasted_config_session_leaves_no_hostname_behind(tmp_path: Path) -> None:
    """The real log, with a real-shaped name, over many keys: one key can hide
    a hole by luck, which is how the leak behind D28 was missed."""
    log = (capture_set("voss_94_lab3") / "paste_log_lab_a.txt").read_text()
    log = log.replace("5520-24T-FabricEngine", "gx-11-s72-p1")
    assert log.count("gx-11-s72-p1") > 100          # it is on nearly every line

    for seed in range(50):
        anon = Anonymizer(bytes([seed % 256, seed // 256]) + b"\x00" * 30)
        anon.learn_from(log)
        out = anon.rewrite(log)
        assert "gx-11-s72-p1" not in out, f"seed {seed}"


def test_the_prompt_is_one_pattern_for_the_whole_tool() -> None:
    """`paste_log` finds the commands in a log with the same shape the
    anonymiser learns the name from. Two spellings of it would mean a log this
    tool can read and cannot anonymise - which is exactly what happened."""
    assert paste_log._PROMPT is identifiers.PROMPT
    assert identifiers.PROMPT in anonymize._NAME_LINES


def test_the_anonymised_log_still_says_what_the_switch_said() -> None:
    """D28's shape-keeping promise, on a file type that did not exist then: the
    copy has to be as good as evidence as the original. Same commands, same
    refusals in the switch's own words, same verdict per line - only the name
    differs.

    Both sides go through ONE anonymiser, which is what `--key-file` is for: a
    log and the config that was pasted into it are one piece of evidence, and
    the names in them have to agree. The second half of this test is what
    happens when they do not.
    """
    lab = capture_set("voss_94_lab3")
    log = (lab / "paste_log_lab_a.txt").read_text().replace(
        "5520-24T-FabricEngine", "gx-11-s72-p1")
    generated = (lab / "paste_test_lab_a_v1.cfg").read_text()
    anon = Anonymizer(KEY)
    anon.learn_from(log)
    anon.learn_from(generated)

    real = paste_log.check(log, generated)
    copy = paste_log.check(anon.rewrite(log), anon.rewrite(generated))

    assert copy.switch != real.switch                      # the name is gone
    assert copy.commands == real.commands
    assert [(e.command, e.said) for e in copy.refused] == [
        (e.command, e.said) for e in real.refused]
    assert [f.status for f in copy.findings] == [f.status for f in real.findings]
    assert len(copy.of(paste_log.REJECTED)) == 5           # D36's five, intact

    # and the pair has to be anonymised together: an anonymised log read against
    # the real file disagrees about every line that carries a name, which is a
    # tool saying "never pasted" about a line that ran.
    mixed = paste_log.check(anon.rewrite(log), generated)
    assert mixed.of(paste_log.NOT_PASTED) != []


# --- the name in a file's NAME, and in our own headers (2026-12-06) -----------
#
# Two more of the same shape as the prompt leak, found by asking the same
# question of every file a user might send: where else is the switch named in a
# place no learner reads? D28 fixed the REPLACING of a learned name inside a
# file name; nothing taught the name when the file name was the only place it
# appeared, because `anonymize_tree` learns a device from the folders a file
# sits in and never from the file itself.

@pytest.mark.parametrize(("name", "learned"), [
    ("gx-11-s72-p1_show_mlt.txt", ["gx-11-s72-p1"]),
    ("fe-01_show_running_config.txt", ["fe-01"]),
    ("r2_node-a_show_isis_adjacencies.txt", ["r2", "node-a"]),
    ("node-b_config.txt", ["node-b"]),
    ("gx-11.s72.p1_show_vlan_basic.txt", ["gx-11.s72.p1"]),   # dots in the name
    ("show_mlt.txt", []),                  # our own --save-raw naming: no device
    ("paste_log_lab_a.txt", []),           # no command word: do not guess
    ("notes.txt", []),
])
def test_the_device_a_capture_s_file_name_starts_with(name, learned) -> None:
    """Only the chunks before the command, and only when a command marks them.
    A chunk learned by mistake is replaced everywhere in the text, so `basic`
    out of `show_vlan_basic` would rewrite the word wherever the switch printed
    it - worse than not guessing."""
    assert identifiers.names_in_file_name(name) == learned


def test_a_folder_of_hand_named_captures_is_renamed(tmp_path: Path) -> None:
    """The leak: contents clean, review list empty, "2 file(s) anonymised" on
    the console - and the real switch in both file names."""
    source = tmp_path / "in"
    source.mkdir()
    prod = capture_set("voss_prod") / "gx-11-s72-p1"
    for name in ("show_mlt.txt", "show_vlan_basic.txt"):
        (source / f"gx-11-s72-p1_{name}").write_text((prod / name).read_text())

    anonymize_tree(source, tmp_path / "out", KEY)

    names = sorted(p.name for p in (tmp_path / "out").iterdir())
    assert len(names) == 2
    assert not any("gx-11-s72-p1" in name for name in names), names
    assert not any("gx-11-s72-p1" in p.read_text()
                   for p in (tmp_path / "out").iterdir())


_OUR_HEADERS = [
    "# NEW SWITCH CONFIG - gx-11-s72-p1 - GENERATED, REVIEW BEFORE PASTING",
    "# ADOPTED FROM gx-11-s72-p1 - 2026-12-06 16:44",
    "# I-SID decision worksheet - gx-11-s72-p1",
    "# Source switch : gx-11-s72-p1",
]


@pytest.mark.parametrize("header", _OUR_HEADERS, ids=lambda h: h.split(" - ")[0][2:])
def test_our_own_file_headers_name_the_switch_to_the_learner(header: str) -> None:
    """A generated config, an extract, an I-SID worksheet and an adopted
    worksheet each name the switch in their first lines and nowhere else, and
    the file is called `<switch>.cfg`. A user sending one - "is this config
    right?" - sends the name with it, twice."""
    anon = Anonymizer(KEY)
    anon.learn_from(header)

    assert "gx-11-s72-p1" in anon.names


def test_a_generated_config_leaves_no_switch_name_behind(tmp_path: Path) -> None:
    """End to end on the file a user is most likely to send: the real config
    the lab pasted, with a real-shaped name."""
    source = tmp_path / "in"
    source.mkdir()
    text = (capture_set("voss_94_lab3") / "paste_test_lab_a_v2.cfg").read_text()
    text = text.replace("lab-a", "gx-11-s72-p1").replace("lab-b", "gx-11-s72-p2")
    (source / "gx-11-s72-p1.cfg").write_text(text)

    anonymize_tree(source, tmp_path / "out", KEY)

    copy = next((tmp_path / "out").iterdir())
    assert "gx-11-s72-p1" not in copy.name
    assert "gx-11-s72-p1" not in copy.read_text()
    assert "gx-11-s72-p2" not in copy.read_text()      # and the SMLT peer


_FAR_ENDS = [
    # a generated config's per-port comment, and the MLT block's own
    "# 1/24 <- fe-old-01 1/1 (esx-prod-07) - single-homed",
    "#   far end: esx-prod-07",
]


@pytest.mark.parametrize("line", _FAR_ENDS, ids=["port comment", "mlt comment"])
def test_the_far_end_of_a_link_is_a_name_too(line: str) -> None:
    """The far end is a SERVER's name, not a switch's, and it comes from LLDP -
    so a raw capture folder teaches it through the neighbour tables. A
    generated config sent on its own carries no neighbour table, and then this
    comment is the only place the name is."""
    anon = Anonymizer(KEY)
    anon.learn_from(line)

    assert "esx-prod-07" in anon.names


def test_an_address_in_brackets_is_an_address_not_a_version(tmp_path: Path) -> None:
    """A session log opens with `host (10.x.y.z) as <login>`, and a sysDescr
    prints its release the same way - `(9.4.0.0)`. The bracket used to decide
    for both, so the switch's management address was filed under "kept as
    software versions" and came out in clear; worse, one such line entered it
    into the run-wide version set, so EVERY later occurrence was kept too.

    The word in front decides now. The release is still kept, because a capture
    that prints one in brackets prints it after a cue somewhere as well.
    """
    raw = tmp_path / "raw"
    (raw / "fe-01").mkdir(parents=True)
    (raw / "fe-01" / "session.log").write_text(
        "# session log: acc-sw-01.example.net (10.125.36.220) as jdoe9\n"
        "Warning: Permanently added '10.125.36.220' (RSA) to the known hosts.\n"
        "\tSysDescr     : 5520-24T-FabricEngine (9.4.0.0)\n"
        "# software version     : 9.4.0.0\n")
    out = tmp_path / "anon"
    anonymize_tree(raw, out, KEY)

    # the folder is a device name, so the copy renames it (decision D45)
    text = "".join(f.read_text() for f in out.rglob("*") if f.is_file())
    assert "10.125.36.220" not in text          # both occurrences, the header too
    assert text.count("9.4.0.0") == 2           # the release is still a release


def test_a_far_end_with_no_sysname_stays_an_address() -> None:
    """LLDP reports a neighbour that gave no sysname by its management address,
    so that parenthesis can hold one. Learning it as a NAME would take it out
    of its subnet: the address pass is prefix-preserving - hosts of one subnet
    stay in one subnet - and the name pass knows nothing of subnets."""
    anon = Anonymizer(KEY)
    anon.learn_from("# 1/24 <- fe-old-01 1/1 (10.20.30.40) - single-homed")

    assert anon.names == set()


def _snapshot_with_a_config(tmp_path: Path) -> Path:
    """A `--save-snapshot --extract-config` file of one ERS switch: the whole
    running-config inside one JSON string."""
    raw = _raw(tmp_path, "ers", "fe-old-01")
    source = tmp_path / "in"
    source.mkdir()
    cli.main(["-c", str(_config_file(tmp_path)), "--offline", str(raw),
              "--no-fabric", "--no-excel", "--extract-config",
              "-s", "fe-old-01:ers", "-o", str(tmp_path / "run"),
              "--save-snapshot", str(source / "snap.json")])
    return source


def _config_file(tmp_path: Path) -> Path:
    path = tmp_path / "config.yaml"
    path.write_text("core_switch_patterns: ['dvr-*']\n")
    return path


def _embedded(path: Path) -> str:
    """The running-configs a snapshot carries, as the text they are."""
    data = json.loads(path.read_text())
    out: list[str] = []

    def walk(obj: object) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                if key == "running_config" and isinstance(value, str):
                    out.append(value)
                else:
                    walk(value)
        elif isinstance(obj, list):
            for value in obj:
                walk(value)

    walk(data)
    return "\n".join(out)


def test_a_whole_config_inside_a_snapshot_is_anonymised_line_by_line(
        tmp_path: Path) -> None:
    """A snapshot keeps the running-config as ONE JSON string, where the
    newlines are `\\n` escapes - so every line-anchored pattern in the
    anonymiser saw one enormous line and matched nothing in it. Measured
    2026-12-06: this file came out with the switch's own name, its location,
    its contact and two RADIUS keys in clear, under a summary that said the
    folder was anonymised. The addresses WERE replaced, which is what made it
    look done: the address passes are the ones that do not care about line
    starts."""
    source = _snapshot_with_a_config(tmp_path)
    before = _embedded(source / "snap.json")
    assert 'snmp-server name "ers-access-01"' in before, "the fixture changed"
    assert "key topsecret" in before

    anonymize_tree(source, tmp_path / "out", KEY)

    after = _embedded(tmp_path / "out" / "snap.json")
    assert after.count("\n") == before.count("\n")      # the shape is kept
    assert "ers-access-01" not in after
    assert 'snmp-server location "site"' not in after
    assert "topsecret" not in after
    assert "key xxxxxxxxx" in after                     # masked, same length


def test_an_anonymised_snapshot_still_replays(tmp_path: Path) -> None:
    """The lifted-and-replaced string has to go back as valid JSON under the
    same keys, or the anonymised capture cannot be used for the one thing a
    snapshot is for."""
    source = _snapshot_with_a_config(tmp_path)
    anonymize_tree(source, tmp_path / "out", KEY)

    code = cli.main(["-c", str(_config_file(tmp_path)), "--no-fabric",
                     "--no-excel", "--from-snapshot",
                     str(tmp_path / "out" / "snap.json"),
                     "-o", str(tmp_path / "replayed")])

    assert code in (0, 1)        # the exit code is the report's verdict


def test_nothing_this_tool_writes_keeps_a_device_name(tmp_path: Path) -> None:
    """The sweep that found four of D45's five leaks, as a test.

    D28's sweep ran over the fixture CAPTURE sets - the files the tool reads -
    and the tool has since grown a dozen writers of its own: a generated
    config, an extract, two worksheets, a commands file, a manifest, a
    snapshot, a handover bundle. Each of them names switches, and some name the
    far end too. The risk every one of D45's findings shares is that the next
    writer added here is the sixth, so this runs with every output flag on and
    anonymises the whole output folder.
    """
    raw = _raw(tmp_path, "voss", "gx-11-s72-p1")
    shutil.copytree(FIXTURES / "ers", raw / "fe-old-01")
    config = tmp_path / "config.yaml"
    config.write_text("core_switch_patterns: ['core-*', 'dvr-*']\n")
    out = tmp_path / "out"

    cli.main(["-c", str(config), "--offline", str(raw), "--no-fabric",
              "--no-excel", "--csv", "--migration-sheets", "--extract-config",
              "--manifest", "--handover", "--plan",
              "-s", "gx-11-s72-p1:voss", "-s", "fe-old-01:ers",
              "--new-switch", "zs-67-k16-h2,zs-67-k16-h5",
              "--new-ports", "28", "--new-uplinks", "4",
              "-o", str(out), "--save-snapshot", str(out / "snap.json")])
    written = sorted(p for p in out.rglob("*") if p.is_file())
    assert len(written) > 30, "the run wrote almost nothing - check the flags"

    anonymize_tree(out, tmp_path / "anon", KEY)

    # every device the captures name: the two switches, the two new ones, and
    # the neighbours the LLDP tables report
    names = ["gx-11-s72-p1", "fe-old-01", "ers-access-01", "old-acc-01",
             "old-agg-02", "core-01", "dvr-01", "dvr-02", "leaf-01",
             "zs-67-k16-h2", "zs-67-k16-h5"]
    left = []
    for path in sorted(p for p in (tmp_path / "anon").rglob("*") if p.is_file()):
        where = path.relative_to(tmp_path / "anon")
        text = path.read_text(errors="replace")
        for name in names:
            if name in str(where):
                left.append(f"{where}  (in the file name)")
            for number, line in enumerate(text.splitlines(), 1):
                if name in line:
                    left.append(f"{where}:{number}: {line.strip()[:90]}")
    assert left == []
