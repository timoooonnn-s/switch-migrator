REAL CAPTURES - Fabric Engine 9.4 (GNS3 lab), 2026-11-28
=========================================================

Taken by hand for docs/CAPTURE-REQUESTS.md, round 1. round1_transcript.md is
the request file exactly as it came back, transcripts included; the .txt files
are single commands cut out of it, with the terminal pager's '--More--' lines
removed (the tool turns paging off, so its own captures never contain them).

Switches: fe-01 .. fe-04 (5520-24T-FabricEngine 9.4.0.0, lab topology of that
day) and one factory-default node ("5520-24T-FabricEngine").

  show_vlan_i_sid.txt / show_i_sid.txt /       fe-01 with a 40-char VLAN name, a
  show_isis_spbm_i_sid_all.txt                 33-char sysname and a c-vid on
                                               1/10-1/15 (request A5)
  fe-02_show_isis_spbm_i_sid_all.txt           the same long sysname, seen from fe-02
  fe-01_show_running_config.txt                fe-01's whole config (request A2)
  factory_*                                    the factory-default node before
                                               anything was pasted (A3 step 1)
  paste_test_lab_a_v1.cfg                      the generated config that was pasted
  paste_log_lab_a.txt                          the paste session, refusals included
  after_paste_show_running_config.txt          the node's config after the paste
  paste_log_alternative_lacp.txt               auto-sense off on all ports, then the
                                               port-side LACP lines (A3 step 4)
  show_i_sid_mac_address_entry.txt /           fe-03, request A1 - EMPTY of host
  show_interfaces_gigabitethernet_fdb_entry.txt  MACs: the hosts were not
                                               verifiably configured. Shape only.

What they settled:
  * 9.x cuts a long VLAN NAME at 31 characters + '~'; HOST_NAME spills into
    ISID NAME with one space. Both parsers handle it.
  * A factory-default 5520 has auto-sense on every port; `mlt N member` is then
    refused, `flex-uni enable` / `encapsulation dot1q` switch it off themselves.
  * `encapsulation dot1q` inside `interface mlt` is invalid input; the switch
    prints `mlt N encapsulation dot1q`.
  * c-vid and untagged-traffic of one I-SID on one port are refused - and the
    whole port list of that line with it.
  * `c-vid <vlan> mlt <id>`, `lacp enable key N` on the MLT and the port-side
    `lacp key N aggregation enable` / `lacp enable` are accepted.
  * The switch prints nothing for an admin-down port or for auto-sense off.
  * `q` at a 9.4 prompt is "% Invalid input" (request A4).

ROUND 2 (same day, all nodes new; only `prompt` set before the tests)
--------------------------------------------------------------------
round2_transcript.md is the request file as it came back.

  r2_paste_log_lab_a.txt                        paste_test_lab_a_v2.cfg pasted on a
                                                fresh node: nothing refused
  r2_after_paste_show_running_config.txt        that node afterwards - every line
                                                stored except `mlt 401 encapsulation
                                                dot1q` (LACP MLT, no members yet)
  r2_after_paste_show_interfaces_gigabitethernet_i_sid.txt
                                                port endpoints only: the two
                                                `c-vid ... mlt N` are not listed
  r2_show_vlan_basic.txt                        a long VLAN name cut at 15 + '~'
  r2_node-a_show_interfaces_gigabitethernet_auto_sense.txt
                                                a new node with auto-sense OFF on
                                                every port (the round-1 node and the
                                                round-2 paste node had it on)
  r2_node-a_show_isis_adjacencies.txt           no adjacency: no fabric formed

ROUND 3 (same day, new nodes)
-----------------------------
round3_transcript.md is the request file as it came back.
round4_transcript.md is R4-1 steps 1-2, the failed manual-fabric attempt.

  r3_fresh_show_interfaces_gigabitethernet_auto_sense.txt
                                    a new node: every port auto-sense Enable/DOWN
                                    (cut at the pager)
  r3_node-a_show_mlt_lacp_no_partner.txt
                                    LACP MLT 403 with a partner but LACP off
                                    globally: no members, LACP down; ENCAP DOT1Q
                                    enable although the config does not print it
  r3_node-a_show_running_config.txt that node's config: no global `lacp enable`,
                                    no `mlt 403 encapsulation dot1q` line
round4b_transcript.md is the rest of round 4 (R4-1 try 2, R4-2, R4-3).
r4_* (2026-11-29, 9.4.0.0, auto-sense off on every port):
  r4_node-a_show_mlt_lacp_flex_uni_up.txt / r4_node-a_show_lacp_interface_up.txt
      - the generated LACP flex-UNI MLT 403 with c-vid 100, up with a partner
  r4_node-a_show_running_config.txt - that MLT, an untagged flex-UNI port 1/2,
      trunk 1/5 with untag-port-default-vlan, access port 1/6 (no default-vlan-id line)
  r4_node-a_show_interfaces_gigabitethernet_vlan*.txt - UNTAG DEFVLAN column, off / on
  r4_node-a_show_interfaces_gigabitethernet_i_sid_untag.txt - C-VID 'untag'
  r4_node-a_show_i_sid_mac_address_entry_empty.txt - no fabric, empty
  r4_node-b_show_running_config_verbose.txt - every default of the image
round5_transcript.md is round 5 (R5-1 fabric + MACs, R5-2 default VLAN), with the
working manual-fabric paste.
r5_* (2026-11-29, manual fabric up):
  r5_node-a_show_i_sid_mac_address_entry_remote.txt - first real I-SID FDB row (NON-LOCAL)
  r5_node-a_show_interfaces_gigabitethernet_fdb_entry.txt / r5_node-a_show_vlan_mac_address_entry.txt
      - only fabric/own MACs (VPCS MAC not learned)
  r5_node-a_show_isis_spbm_i_sid_all.txt - I-SID 30100 config + discover
  r5_node-b_show_spanning_tree_mstp_port_role.txt
  r5_node-b_show_interfaces_gigabitethernet_vlan.txt - trunk default 51, VLANs 50,51
round6_transcript.md: R6-1, a bounced flex-UNI port that still learns nothing.
  r6_node-a_show_interfaces_gigabitethernet_state.txt - 1/2 up, Flex UNI enable
  r6_node-a_show_interfaces_gigabitethernet_i_sid.txt - "1 out of 2" endpoints (the MLT one not listed)
