"""Before pasting: does the generated config fit the switch? (preflight.py)"""

import shutil
from pathlib import Path

from switch_migrator import cli, preflight
from switch_migrator.models import MltState, Platform, PortState, SwitchAudit

FIXTURES = Path(__file__).parent / "fixtures"

GENERATED = """\
mlt 401 enable name "f11"
mlt 401 member 1/1,1/2
mlt 402 enable name "f13"
mlt 402 member 1/3
interface mlt 401
smlt
exit
interface GigabitEthernet 1/1
no shutdown
exit
interface GigabitEthernet 1/5
flex-uni enable
exit
interface GigabitEthernet 1/24
flex-uni enable
exit
interface GigabitEthernet 1/30
flex-uni enable
exit
i-sid 2500695 elan
untagged-traffic port 1/5
exit
"""

RUNNING = """\
interface GigabitEthernet 1/24
isis
isis enable
exit
i-sid 2500695 elan
c-vid 695 port 1/9
exit
"""


def _new_switch() -> SwitchAudit:
    ports = [PortState(f"1/{n}", oper_up=False) for n in range(1, 25)]
    ports[4].oper_up = True
    ports[4].lldp_neighbor = "srv-07"           # 1/5: something is plugged in
    audit = SwitchAudit("leaf-a", "leaf-a", Platform.VOSS, reachable=True, ports=ports,
                        mlts=[MltState(401, members=["1/1", "1/7"]),
                              MltState(402, members=["1/3"])],
                        running_config=RUNNING)
    audit.port_isid_rows = [{"port": "1/5", "isid": 30100, "vlan": None}]
    return audit


def _found(result: preflight.PreflightResult) -> dict[str, list[tuple[str, str]]]:
    out: dict[str, list[tuple[str, str]]] = {}
    for f in result.findings:
        out.setdefault(f.where, []).append((f.level, f.what))
    return out


def test_a_file_that_does_not_fit_is_caught_before_the_paste() -> None:
    found = _found(preflight.check("leaf-a", GENERATED, _new_switch()))

    assert found["1/30"][0][0] == preflight.ERROR                  # no such port
    assert found["1/24"] == [(preflight.ERROR,
                              "runs IS-IS: a fabric uplink, not an access port")]
    levels_1_5 = [level for level, _ in found["1/5"]]
    assert levels_1_5 == [preflight.WARN, preflight.WARN]          # up + I-SID 30100
    assert found["MLT 401"][0][0] == preflight.ERROR               # other members
    assert found["MLT 402"][0][0] == preflight.WARN                # pasted before?
    assert found["I-SID 2500695"][0][0] == preflight.NOTE
    assert "1/1" not in found                                      # fine as it is


def test_a_switch_that_fits_has_no_findings() -> None:
    audit = _new_switch()
    audit.mlts, audit.port_isid_rows, audit.running_config = [], [], ""
    audit.ports[4].oper_up = False
    generated = GENERATED.replace("interface GigabitEthernet 1/30\nflex-uni enable\nexit\n", "")
    generated = generated.replace("interface GigabitEthernet 1/24\n",
                                  "interface GigabitEthernet 1/23\n")
    result = preflight.check("leaf-a", generated, audit)
    assert result.findings == []


def test_an_unreadable_switch_cannot_be_checked() -> None:
    assert preflight.check("leaf-a", GENERATED, None).problem


def test_preflight_reads_the_switches_the_files_name(tmp_path: Path, capsys) -> None:
    raw = tmp_path / "raw"
    shutil.copytree(FIXTURES / "voss", raw / "leaf-a")
    new = tmp_path / "new"
    new.mkdir()
    (new / "leaf-a.cfg").write_text("interface GigabitEthernet 1/9\nflex-uni enable\nexit\n")
    config = tmp_path / "config.yaml"
    config.write_text("core_switch_patterns: ['dvr-*']\n")
    code = cli.main(["-c", str(config), "--preflight", str(new), "--offline", str(raw),
                     "--no-excel", "-o", str(tmp_path / "out")])
    err = capsys.readouterr().err
    assert code == 1
    assert "1/9: does not exist on this switch" in err


def test_a_port_in_an_auto_sense_fabric_mlt_is_refused() -> None:
    """On a ZTP'd box auto-sense bundles its fabric links into an MLT of its
    own (512 in the lab); turning auto-sense off on one of them cut the fabric."""
    audit = _new_switch()
    audit.mlts.append(MltState(512, name="auto-nni", members=["1/22"]))
    generated = "interface GigabitEthernet 1/22\nno auto-sense enable\nexit\n"
    found = _found(preflight.check("leaf-a", generated, audit))
    assert found["1/22"][0][0] == preflight.ERROR
    assert "MLT 512" in found["1/22"][0][1]


def test_lacp_mlts_on_a_switch_with_lacp_off_globally_are_refused() -> None:
    generated = "mlt 403 enable name \"f13\"\ninterface mlt 403\nlacp enable key 403\nexit\n"
    audit = _new_switch()
    audit.mlts = []
    found = _found(preflight.check("leaf-a", generated, audit))
    assert found["LACP"][0][0] == preflight.ERROR
    # a generated file sets it itself
    assert "LACP" not in _found(preflight.check("leaf-a", generated + "lacp enable\n", audit))
    audit.running_config += "lacp enable\n"
    assert "LACP" not in _found(preflight.check("leaf-a", generated, audit))


# a LACP MLT as the generator really writes it: no 'mlt N member' line at all -
# the members join from their own side (new_switch_config._render_lag)
LACP_GENERATED = """\
mlt 403 enable name "srv-lag"
interface mlt 403
smlt
lacp enable key 403
flex-uni enable
exit
interface GigabitEthernet 1/1
lacp key 403 aggregation enable
lacp enable
no shutdown
exit
interface GigabitEthernet 1/2
lacp key 403 aggregation enable
lacp enable
no shutdown
exit
lacp enable
"""


def test_a_lacp_mlt_clashing_with_an_existing_id_is_an_error() -> None:
    """A LACP MLT has no `mlt N member` line, so the member set came back empty
    for every one of them and the clash fell through to "exists already with
    the same members - pasted before?" having compared nothing.

    The id that most often already exists on a switch fresh from ZTP is
    auto-sense's own fabric MLT - and `_member_findings` skips its ports
    because the file creates that id, so this was the only check left."""
    audit = _new_switch()
    audit.mlts = [MltState(403, "auto-sense", members=["1/47", "1/48"])]
    audit.port_isid_rows, audit.running_config = [], "lacp enable\n"
    (level, what) = _found(preflight.check("leaf-a", LACP_GENERATED, audit))["MLT 403"][0]
    assert level == preflight.ERROR
    assert "exists with members 1/47,1/48" in what
    assert "the file gives it 1/1,1/2" in what


def test_an_mlt_whose_members_the_file_does_not_name_claims_nothing() -> None:
    """Neither spelling of the LACP key and no member line: nothing was
    compared, so nothing is claimed."""
    audit = _new_switch()
    audit.mlts = [MltState(403, members=["1/47"])]
    audit.port_isid_rows, audit.running_config = [], ""
    bare = "mlt 403 enable name \"srv-lag\"\ninterface mlt 403\nflex-uni enable\nexit\n"
    (level, what) = _found(preflight.check("leaf-a", bare, audit))["MLT 403"][0]
    assert level == preflight.WARN
    assert "the file does not name any" in what
