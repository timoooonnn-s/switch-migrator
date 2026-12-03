"""Generating the new switches' MLT blocks from a filled-in cabling sheet."""

import csv
from pathlib import Path

from switch_migrator import cabling_sheet as CS
from switch_migrator import mlt_generate as G

HEADERS = ["Port ID", "Type", "End device / neighbor", "NEW switch", "NEW port",
           "NEW MLT ID", "NEW MLT name", "NEW VLAN", "Old switch", "Old port",
           "MLT ID", "MLT name", "LACP", "MLT VLANs", "Port VLANs", "Port I-SIDs",
           "Usage", "Plan note"]


def _sheet(tmp_path: Path, rows: list[dict]) -> CS.Sheet:
    path = tmp_path / "cabling.csv"
    with path.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(HEADERS)
        for r in rows:
            w.writerow([r.get(h, "") for h in HEADERS])
    return CS.load(path)


def _member(port: str, new_port: str, **kw) -> dict:
    row = {"Old switch": "gx-01", "Old port": port, "NEW switch": "leaf-01",
           "NEW port": new_port, "MLT ID": "35", "MLT name": "MLT035.srv",
           "Type": "mlt", "LACP": "yes"}
    row.update(kw)
    return row


def _peer_member(port: str, new_port: str, **kw) -> dict:
    """The other leg of an SMLT: the OTHER old switch of the old pair.

    One old port is one cable, so the two legs can never be the same (old
    switch, old port) - `cabling_sheet._drop_duplicate_links` now says so.
    """
    return _member(port, new_port, **{"Old switch": "gx-02",
                                      "NEW switch": "leaf-02", **kw})


def test_an_old_mlt_becomes_one_block_with_its_members(tmp_path):
    result = G.plan(_sheet(tmp_path, [
        _member("1/1", "1/11"), _member("1/2", "1/12")]))
    assert len(result.plans) == 1
    p = result.plans[0]
    # named by the standard on its first new port - not after the old name,
    # which often names the device
    assert (p.switch, p.mlt_id, p.name) == ("leaf-01", 35, "f111")
    assert p.members == ["1/11", "1/12"]
    assert p.smlt
    assert p.flex_uni
    assert "carried over from gx-01" in p.id_source
    assert p.problems == []


def test_the_sheets_new_id_and_name_win(tmp_path):
    result = G.plan(_sheet(tmp_path, [
        _member("1/1", "1/11", **{"NEW MLT ID": "77", "NEW MLT name": "srv-lag"}),
        _member("1/2", "1/12", **{"NEW MLT ID": "77", "NEW MLT name": "srv-lag"}),
    ]))
    p = result.plans[0]
    assert (p.mlt_id, p.name) == (77, "srv-lag")
    assert p.id_source == "sheet"
    assert "was: gx-01 MLT 35" in G.render(result)


def test_a_new_id_on_only_some_rows_still_groups_them(tmp_path):
    """Half-filled is the normal state of a sheet mid-window; the id the
    planner did write is the one that counts."""
    result = G.plan(_sheet(tmp_path, [
        _member("1/1", "1/11", **{"NEW MLT ID": "77"}),
        _member("1/2", "1/12", **{"NEW MLT ID": "77", "NEW MLT name": "srv-lag"}),
    ]))
    assert len(result.plans) == 1
    assert result.plans[0].name == "srv-lag"


def test_two_old_mlts_consolidated_onto_one_new_id(tmp_path):
    result = G.plan(_sheet(tmp_path, [
        _member("1/1", "1/11", **{"NEW MLT ID": "77"}),
        _member("1/2", "1/12", **{"NEW MLT ID": "77"}),
        {"Old switch": "gx-02", "Old port": "1/1", "NEW switch": "leaf-01",
         "NEW port": "1/13", "MLT ID": "36", "NEW MLT ID": "77", "Type": "mlt"},
    ]))
    p = result.plans[0]
    assert p.members == ["1/11", "1/12", "1/13"]
    assert any("consolidates 2 old MLTs" in x for x in p.problems)


def test_a_plain_access_port_is_not_an_mlt(tmp_path):
    result = G.plan(_sheet(tmp_path, [
        {"Old switch": "gx-01", "Old port": "1/7", "NEW switch": "leaf-01",
         "NEW port": "1/7", "Type": "access"}]))
    assert result.plans == []


def test_an_aggregation_of_one_is_flagged_without_smlt(tmp_path):
    result = G.plan(_sheet(tmp_path, [_member("1/1", "1/11")]), smlt=False)
    assert any("only one member" in x for x in result.plans[0].problems)


def test_a_one_member_smlt_leg_is_the_normal_server_shape(tmp_path):
    """Production: f110, f143 ... - one port per vIST peer. Nothing to flag."""
    result = G.plan(_sheet(tmp_path, [
        _member("1/10", "1/1", **{"MLT ID": "196", "MLT name": "f110"}),
        _member("1/10", "1/1", **{"MLT ID": "196", "MLT name": "f110",
                                  "Old switch": "gx-02", "NEW switch": "leaf-02"}),
    ]))
    assert [p.problems for p in result.plans] == [[], []]
    assert result.problems == []


def test_a_member_not_recorded_yet_is_named(tmp_path):
    result = G.plan(_sheet(tmp_path, [
        _member("1/1", "1/11"),
        _member("1/2", "", **{"NEW switch": ""}),            # not patched yet
        _member("1/3", "", **{"NEW switch": "", "Usage": "UNUSED"}),  # dead: ignored
    ]))
    assert any("1 more link(s) of the old aggregation" in x
               for x in result.plans[0].problems)


def _config_lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.strip() and not line.startswith("#")]


def test_lacp_is_carried_from_the_sheet_never_invented(tmp_path):
    static = G.plan(_sheet(tmp_path, [
        _member("1/1", "1/11", LACP="no"), _member("1/2", "1/12", LACP="no")]))
    assert static.plans[0].lacp is False
    assert not any("lacp" in x for x in _config_lines(G.render(static)))

    unknown = G.plan(_sheet(tmp_path, [
        _member("1/1", "1/11", LACP=""), _member("1/2", "1/12", LACP="")]))
    assert unknown.plans[0].lacp is None
    assert not any("lacp" in x for x in _config_lines(G.render(unknown)))
    assert any("LACP unknown" in x for x in unknown.plans[0].problems)

    forced = G.plan(_sheet(tmp_path, [
        _member("1/1", "1/11", LACP=""), _member("1/2", "1/12", LACP="")]), lacp=True)
    assert "lacp enable key 35" in G.render(forced)


def test_a_lacp_cell_that_is_not_yes_or_no_is_a_row_problem(tmp_path):
    sheet = _sheet(tmp_path, [_member("1/1", "1/11", LACP="maybe")])
    assert sheet.rows[0].lacp is None
    assert any("neither yes nor no" in x for x in sheet.rows[0].problems)


def test_an_id_claimed_twice_on_one_switch_is_a_problem(tmp_path):
    result = G.plan(_sheet(tmp_path, [
        _member("1/1", "1/11"), _member("1/2", "1/12"),
        {"Old switch": "gx-02", "Old port": "1/1", "NEW switch": "leaf-01",
         "NEW port": "1/13", "MLT ID": "35", "Type": "mlt"},
        {"Old switch": "gx-02", "Old port": "1/2", "NEW switch": "leaf-01",
         "NEW port": "1/14", "MLT ID": "35", "Type": "mlt"},
    ]))
    assert any("claimed twice" in p for p in result.problems)
    assert any("Set a NEW MLT ID" in p for p in result.problems)


def test_two_neighbors_on_an_uplink_is_the_normal_smlt_shape(tmp_path):
    """An uplink to a vIST pair legitimately sees two different LLDP
    neighbors - that must not be reported as a fault."""
    result = G.plan(_sheet(tmp_path, [
        _member("1/1", "1/49", **{"Type": "uplink",
                                  "End device / neighbor": "dvr-01"}),
        _member("1/2", "1/50", **{"Type": "uplink",
                                  "End device / neighbor": "dvr-02"}),
    ]))
    assert result.plans[0].problems == []


def test_two_neighbors_on_a_server_lag_is_worth_a_note(tmp_path):
    result = G.plan(_sheet(tmp_path, [
        _member("1/1", "1/11", **{"End device / neighbor": "srv-a"}),
        _member("1/2", "1/12", **{"End device / neighbor": "srv-b"}),
    ]))
    assert any("vIST/SMLT pair" in x for x in result.plans[0].problems)


def test_three_neighbors_cannot_be_a_pair_and_is_a_fault(tmp_path):
    result = G.plan(_sheet(tmp_path, [
        _member("1/1", "1/11", **{"End device / neighbor": "srv-a"}),
        _member("1/2", "1/12", **{"End device / neighbor": "srv-b"}),
        _member("1/3", "1/13", **{"End device / neighbor": "srv-c"}),
    ]))
    assert any("must terminate on ONE device" in x
               for x in result.plans[0].problems)


def test_an_smlt_on_only_one_peer_is_called_out(tmp_path):
    """The failure mode this exists for: an SMLT configured on one peer only
    is a single point of failure that looks redundant."""
    rows = [                                    # MLT 35 correctly on both peers
        _member("1/1", "1/11"), _member("1/2", "1/12"),
        _peer_member("1/1", "1/11"), _peer_member("1/2", "1/12"),
    ]
    rows += [                                   # MLT 36 only on leaf-01
        {"Old switch": "gx-01", "Old port": "1/3", "NEW switch": "leaf-01",
         "NEW port": "1/13", "MLT ID": "36", "Type": "mlt"},
        {"Old switch": "gx-01", "Old port": "1/4", "NEW switch": "leaf-01",
         "NEW port": "1/14", "MLT ID": "36", "Type": "mlt"},
    ]
    result = G.plan(_sheet(tmp_path, rows))
    assert any("MLT 36 exists on only one new switch" in p
               for p in result.problems)
    assert not any("MLT 35 exists on only one" in p for p in result.problems)


def test_a_single_leaf_migration_does_not_complain_about_pairing(tmp_path):
    result = G.plan(_sheet(tmp_path, [
        _member("1/1", "1/11"), _member("1/2", "1/12")]))
    assert not any("only one new switch" in p for p in result.problems)


def test_an_unfilled_sheet_says_what_to_do(tmp_path):
    result = G.plan(_sheet(tmp_path, [
        {"Old switch": "gx-01", "Old port": "1/1", "MLT ID": "35"}]))
    assert result.plans == []
    assert any("fill those in" in p for p in result.problems)


# --------------------------- rendering -------------------------------------

def test_the_emitted_block_matches_the_devices_own_syntax(tmp_path):
    """One block per MLT: its member ports in full, then the MLT, then the
    interface block - the order and the contents of the production paste
    (capture C6, 2026-12-03), not the four sections a running-config prints."""
    result = G.plan(_sheet(tmp_path, [
        _member("1/1", "1/11", **{"Port VLANs": "695", "Port I-SIDs": "2500695"}),
        _member("1/2", "1/12", **{"Port VLANs": "695", "Port I-SIDs": "2500695"}),
    ]))
    text = G.render(result, source="cabling.xlsx")
    assert 'mlt 35 enable name "f111"' in text
    # an LACP MLT: members join from the port side
    assert "mlt 35 member" not in text
    # auto-sense is opt-in now: neither production capture has the line
    assert "auto-sense" not in text
    for port in ("1/11", "1/12"):
        # no `untagged-frames-discard`: this sheet does not say the links are
        # tagged, and a port that discards untagged frames while its service
        # is untagged forwards nothing
        assert (f"interface GigabitEthernet {port}\n"
                f"no flex-uni enable\n"
                f"encapsulation dot1q\n"
                f"default-vlan-id 0\n"
                f"no shutdown\n"
                f"lacp key 35 aggregation enable timeout-time short\n"
                f"lacp enable\n"
                f"slpp-guard enable timeout 0\n"
                f"spanning-tree bpduguard enable timeout 0\n"
                f"no spanning-tree mstp force-port-state enable\n"
                f"y\n"
                f"exit") in text
    # the member ports come before the MLT they join, per MLT
    assert text.index("lacp key 35 aggregation") < text.index("mlt 35 enable")
    assert "interface mlt 35\nsmlt\nlacp enable key 35\nflex-uni enable\nexit" in text
    assert text.rstrip().endswith("lacp enable")         # on globally, last
    # the context a human needs to check it against reality
    assert "carried VLAN(s): 695" in text
    assert "I-SID(s): 2500695" in text
    assert "REVIEW BEFORE PASTING" in text


def test_no_service_configuration_is_ever_invented(tmp_path):
    """I-SIDs and c-vids come from the extract/worksheet, which have their own
    rules about guessing. This file must not contain any."""
    result = G.plan(_sheet(tmp_path, [
        _member("1/1", "1/11", **{"Port I-SIDs": "2500695"}),
        _member("1/2", "1/12", **{"Port I-SIDs": "2500695"}),
    ]))
    for line in G.render(result).splitlines():
        if line.startswith("#") or not line.strip():
            continue
        assert not line.startswith(("i-sid", "c-vid", "untagged-traffic",
                                    "vlan ")), line


def test_no_smlt_emits_a_plain_mlt(tmp_path):
    result = G.plan(_sheet(tmp_path, [
        _member("1/1", "1/11"), _member("1/2", "1/12")]), smlt=False)
    text = G.render(result)
    assert "interface mlt 35" in text
    assert "\nsmlt\n" not in text


def test_blocks_are_grouped_per_new_switch(tmp_path):
    result = G.plan(_sheet(tmp_path, [
        _member("1/1", "1/11"), _member("1/2", "1/12"),
        _peer_member("1/1", "1/11"), _peer_member("1/2", "1/12"),
    ]))
    text = G.render(result)
    assert "===== leaf-01 =====" in text
    assert "===== leaf-02 =====" in text
    assert text.index("===== leaf-01 =====") < text.index("===== leaf-02 =====")


def test_problems_are_printed_before_the_config(tmp_path):
    result = G.plan(_sheet(tmp_path, [_member("1/1", "1/11")]), smlt=False)
    text = G.render(result)
    assert "[!] only one member" in text
    assert text.index("[!]") < text.index("mlt 35 enable")


def test_members_are_ordered_numerically_not_alphabetically(tmp_path):
    result = G.plan(_sheet(tmp_path, [
        _member("1/1", "1/2"), _member("1/2", "1/10"), _member("1/3", "1/1")]))
    assert result.plans[0].members == ["1/1", "1/2", "1/10"]


def test_on_a_planned_sheet_a_blank_new_mlt_id_means_a_plain_port(tmp_path):
    """--plan turns a one-link MLT into a plain port and leaves NEW MLT ID
    blank. Regrouping by the old MLT id brought back an MLT that the
    per-switch config from the same plan does not have."""
    result = G.plan(_sheet(tmp_path, [
        _member("1/1", "1/24", **{"Plan note": "single-homed; was MLT 35 with "
                                               "one link - planned as a plain port"}),
        _member("1/5", "1/1", **{"MLT ID": "36", "NEW MLT ID": "401",
                                 "Plan note": "dual-homed (MLT 36 on gx-01)"}),
    ]))
    assert [p.mlt_id for p in result.plans] == [401]


def test_without_a_plan_the_old_mlt_still_groups_its_links(tmp_path):
    result = G.plan(_sheet(tmp_path, [_member("1/1", "1/11"), _member("1/2", "1/12")]))
    assert [p.mlt_id for p in result.plans] == [35]


def test_a_static_mlt_keeps_its_member_line_and_tagging_is_global(tmp_path):
    """Without LACP the members are named on the MLT; a tagged MLT says so at
    the global level - inside `interface mlt` 9.4 calls it invalid input."""
    result = G.plan(_sheet(tmp_path, [
        _member("1/1", "1/11", LACP="no", **{"Port VLANs": "695"}),
        _member("1/2", "1/12", LACP="no", **{"Port VLANs": "695"}),
    ]))
    for p in result.plans:
        p.tagged = True
    text = G.render(result)
    assert "mlt 35 member 1/11,1/12" in text
    assert "mlt 35 encapsulation dot1q" in text
    assert "lacp" not in text.split("interface mlt 35")[1]
    # a static member port gets the whole block too, just no LACP lines
    assert ("interface GigabitEthernet 1/11\n"
            "no flex-uni enable\n"
            "encapsulation dot1q\n"
            "untagged-frames-discard\n"
            "default-vlan-id 0\n"
            "no shutdown\n"
            "slpp-guard enable timeout 0\n") in text    # tagged: see above
    assert not text.rstrip().endswith("lacp enable")   # nothing runs LACP here


def test_an_old_id_a_voss_switch_cannot_take_is_named(tmp_path):
    """An ERS LACP bundle with no MLT behind it carries an id above any real
    one (1030); carried over it would be `mlt 1030` on a VOSS switch."""
    result = G.plan(_sheet(tmp_path, [
        _member("7", "1/11", **{"MLT ID": "1030", "MLT name": "lacp key 30"}),
        _member("8", "1/12", **{"MLT ID": "1030", "MLT name": "lacp key 30"}),
    ]))
    assert any("set a NEW MLT ID" in p for p in result.plans[0].problems)
