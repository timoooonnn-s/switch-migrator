# What the tool still needs from you

Every item names the finding or feature it unblocks. Captures are **text**, not
screenshots.

* **Lab output (section A): paste it into this file**, into the empty `text`
  block under each item. Paste the terminal as it is, prompts included, so each
  command is visible above its output. Long output is fine.
* **Output from work (B, C): one file per command** in one folder per switch,
  named like `--save-raw` does (`show running-config` →
  `show_running_config.txt`), anonymised first (below).

Three groups:

* **A — VOSS / Fabric Engine from the GNS3 lab.** Syntax and table shapes only;
  nothing company-specific. Can be done now.
* **B — ERS / BOSS from work.** No virtual ERS exists, so these need real gear.
* **C — company outputs and standards.** Need someone at work to look or decide.

From work, anonymise before it leaves the building:

```bash
switch-migrator -i switches.yaml --migration-sheets --save-raw   # or capture by hand
switch-migrator anonymize output/raw raw-anon                     # a new folder
```

Every replaced value keeps its length (some tables are read by column
position), names map the same way in every file, and keys, passwords, SNMP
users, location and contact are masked. It is best effort: skim the copy for
names in free text (banners, descriptions) before sending it.

---

## A — VOSS / Fabric Engine, GNS3 lab (9.4)

### Round 1 (2026-11-28) - what it settled

Everything pasted in round 1 is kept verbatim in
`tests/fixtures/voss_94_lab3/round1_transcript.md`, and cut into fixtures the
tests now run against (see the README there).

| Request | Result | What changed |
|---|---|---|
| A1 flex-UNI MACs | Inconclusive: the I-SID FDB was empty, the I-SID config and the ping were not in the output | Asked again, from scratch: R2-1 |
| A2 LACP syntax | fe-01 had no LACP MLT any more (lab reset); its full 9.4 config is a fixture now | Answered by A3 step 4 instead |
| A3 paste test | 7 lines refused - see below | Generator fixed; paste the new file: R2-2 |
| A4 `q` at a prompt | `% Invalid input` on 9.4 | `q` is now sent only when paging could not be turned off |
| A5 long names | VLAN NAME cut at 31 + `~`; HOST_NAME spills one space into ISID NAME | Both parsers pinned to these captures |

The paste test found, on a factory-default 5520:
* **auto-sense is on for every port**, and `mlt N member` is refused on such a
  port ("Manual configuration not allowed on Auto-Sense port") → every port in
  the file now gets `no auto-sense enable` first;
* `encapsulation dot1q` inside `interface mlt` is invalid → `mlt N encapsulation
  dot1q`, the form the switch prints;
* `c-vid` and `untagged-traffic` of one I-SID on one port are refused - and the
  whole port list of that line with it → only the c-vid is emitted (and named
  as a problem), and every port gets a line of its own;
* `c-vid … mlt N`, `lacp enable key N` and the port-side `lacp key N aggregation
  enable` / `lacp enable` are accepted → LACP members now join from the port.

**Before each round-2 item:** your lab is reset often, so every item starts
from **fresh, factory-default nodes** and sets up what it needs itself. Nothing
from round 1 is assumed to exist. Paste into the empty `text` blocks, prompts
included.

### R2-1. Where flex-UNI MACs are learned — **highest priority**
Unblocks: verification and the MAC check on the new switches (idea 1).

Topology - two fresh FE nodes, **node-a** and **node-b**, two VPCS:

```
node-a 1/1  <--->  node-b 1/1      (the fabric: auto-sense forms it by itself)
node-a 1/2  <--->  VPCS-1
node-b 1/2  <--->  VPCS-2
```

Start all four, wait about two minutes, then on **both** nodes:

```
enable
configure terminal
interface gigabitEthernet 1/2
no auto-sense enable
default-vlan-id 0
flex-uni enable
no shutdown
exit
i-sid 30100 elan
untagged-traffic port 1/2
exit
end
```

VPCS-1: `ip 10.30.100.11/24` · VPCS-2: `ip 10.30.100.12/24` · then on VPCS-1
`ping 10.30.100.12` (paste the ping output too - it proves the path works).

Right after the ping, on **node-a**:

```
show isis adjacencies
show interfaces gigabitEthernet auto-sense
show i-sid
show interfaces gigabitEthernet i-sid
show i-sid mac-address-entry
show interfaces gigabitEthernet fdb-entry
show vlan mac-address-entry
```

If the ping does not answer: paste what you have anyway, plus `show isis
adjacencies` on node-b - then I know whether the fabric or the service is
missing.

Output (VPCS-1 ping and node-a):

```text
PC1> ping 10.30.100.12
ping 10.30.100.12

host (10.30.100.12) not reachable

PC1> 

node-a:1#
node-a:1#
show isis adjacencies
show interfaces gigabitEthernet auto-sense
show i-sid
show interfaces gigabitEthernet i-sid
show i-sid mac-address-entry
show interfaces gigabitEthernet fdb-entry
show vlan mac-address-entry


node-a:1#show isis adjacencies
************************************************************************************
                Command Execution Time: Sat Nov 28 15:31:02 2026 UTC
************************************************************************************

==================================================================================================================================
                                                         ISIS Adjacencies
==================================================================================================================================
INTERFACE         L STATE        UPTIME PRI HOLDTIME   SYSID             HOST-NAME                 STATUS   AREA       AREA-NAME   
----------------------------------------------------------------------------------------------------------------------------------

----------------------------------------------------------------------------------------------------------------------------------
Home:   0 out of 0 interfaces have formed an adjacency
Remote: 0 out of 0 interfaces have formed an adjacency
----------------------------------------------------------------------------------------------------------------------------------

node-a:1#show interfaces gigabitEthernet auto-sense
************************************************************************************
                Command Execution Time: Sat Nov 28 15:31:03 2026 UTC
************************************************************************************

====================================================================================================
                                Port Auto-sense
====================================================================================================
-----------------------------------------------------------------------------------------------------------
PORT     AUTO-SENSE   AUTO-SENSE         AUTO-SENSE       AUTO-SENSE         AUTO-SENSE  
NUM      STATUS       STATE              PORT-DATA-ISID   PORT-WAIT-INTERVAL NO-NNI      
-----------------------------------------------------------------------------------------------------------
1/1      Disable      OFF                --               35                 Disable     
1/2      Disable      OFF                --               35                 Disable     
1/3      Disable      OFF                --               35                 Disable     
1/4      Disable      OFF                --               35                 Disable     
1/5      Disable      OFF                --               35                 Disable     
1/6      Disable      OFF                --               35                 Disable     
1/7      Disable      OFF                --               35                 Disable     
1/8      Disable      OFF                --               35                 Disable     
1/9      Disable      OFF                --               35                 Disable     
1/10     Disable      OFF                --               35                 Disable     
1/11     Disable      OFF                --               35                 Disable     
1/12     Disable      OFF                --               35                 Disable     

1/13     Disable      OFF                --               35                 Disable     
1/14     Disable      OFF                --               35                 Disable     
1/15     Disable      OFF                --               35                 Disable     
1/16     Disable      OFF                --               35                 Disable     
1/17     Disable      OFF                --               35                 Disable     
1/18     Disable      OFF                --               35                 Disable     
1/19     Disable      OFF                --               35                 Disable     
1/20     Disable      OFF                --               35                 Disable     
1/21     Disable      OFF                --               35                 Disable     
1/22     Disable      OFF                --               35                 Disable     
1/23     Disable      OFF                --               35                 Disable     
1/24     Disable      OFF                --               35                 Disable     
1/25     Disable      OFF                --               35                 Disable     
1/26     Disable      OFF                --               35                 Disable     

node-a:1#how i-sid
          ^
% Invalid input detected at '^' marker.
node-a:1#show interfaces gigabitEthernet i-sid
************************************************************************************
                Command Execution Time: Sat Nov 28 15:31:03 2026 UTC
************************************************************************************

==================================================================================================================================
                                                          PORT Isid Info
==================================================================================================================================
                ISID                   ISID                                 ISID                                        MAC     
PORTNUM IFINDEX ID       VLANID C-VID  TYPE     ORIGIN                      NAME                             BPDU       SUNI    
----------------------------------------------------------------------------------------------------------------------------------
1/2     193     30100    N/A    untag  ELAN     C  ---  -  ---  -  -  --    ISID-30100                       disabled   FALSE   
----------------------------------------------------------------------------------------------------------------------------------

1 out of 1 Total Num of i-sid endpoints displayed

ORIGIN Legend:
C: manually configured; D: discovered by FA or EPT; M: FA management; E: discovered by EAP
A: auto-sense; R: multi-area redist; RV: radius created vlan; S: static routed multicast
l: discover by local switch  r: discover by remote VIST switch
node-a:1#show i-sid mac-address-entry
************************************************************************************
                Command Execution Time: Sat Nov 28 15:31:03 2026 UTC
************************************************************************************

============================================================================================================================================
                                                              I-SID Fdb Table
============================================================================================================================================
I-SID     STATUS     MAC-ADDRESS        INTERFACE        TYPE       DEST-MAC           BVLAN DEST-SYSNAME       AREA-ROLE  AREA-NAME        
--------------------------------------------------------------------------------------------------------------------------------------------

c: customer vid   u: untagged-traffic
C: manually configured; D: discovered by FA or EPT
M: FA management; E: discovered by EAP; A: auto-sense
l: discover by local switch  r: discover by remote VIST switch

All 0 out of 0 Total Num of i-sid FDB Entries displayed
node-a:1#show interfaces gigabitEthernet fdb-entry
************************************************************************************
                Command Execution Time: Sat Nov 28 15:31:03 2026 UTC
************************************************************************************

====================================================================================================
                                    Port Fdb
====================================================================================================
VLAN            MAC                           SMLT  
ID   STATUS     ADDRESS            INTERFACE  REMOTE
-----------------------------------------------------------------------------------------------------------

c: customer vid   u: untagged-traffic

0 out of 2 entries in all fdb(s) displayed.

node-a:1#show vlan mac-address-entry
************************************************************************************
                Command Execution Time: Sat Nov 28 15:31:03 2026 UTC
************************************************************************************

=======================================================================================================
                                               Vlan Fdb
=======================================================================================================
VLAN            MAC                                   SMLT                       
ID   STATUS     ADDRESS            INTERFACE          REMOTE   TUNNEL            
-------------------------------------------------------------------------------------------------------
4051 self       09:00:2b:00:00:05  Port-cpp           false    -                 
4051 self       0c:19:10:50:00:84  Port-cpp           false    -                 
4052 self       09:00:2b:00:00:05  Port-cpp           false    -                 
4052 self       0c:19:10:50:00:84  Port-cpp           false    -                 

c: customer vid   u: untagged-traffic

4 out of 4 entries in all fdb(s) displayed.

Total peer MAC move count : 0

node-a:1#
node-a:1#
```

### R2-2. Paste test, round 2 — **checks the fixes**
Unblocks: the two remaining `[UNVERIFIED]` lines (`mlt N encapsulation dot1q`,
LACP members from the port side), and the static `mlt N member` line once
auto-sense is off.

One more fresh node, **node-c**, no cables needed (down ports take
configuration like up ones). `enable`, `configure terminal`, then paste
`docs/lab/paste-test-lab-a.cfg` (regenerated - it is not the round-1 file) as
it is. Then:

```
end
show running-config
show mlt
show lacp interface gigabitEthernet 1/1
show interfaces gigabitEthernet i-sid
show i-sid
```

Output (the paste and the five commands):

```text
Login: rwa
rrwa
Password: wa
***


        This is an initial attempt using the default password.
        Please change the password to continue.

Enter the New password : rwa
***
Re-enter the New password : rwa
***

Password changed successfully

5520-24T-FabricEngine:1>

1 2026-11-28T15:34:34.007Z 5520-24T-FabricEngine CP1 - 0x00414601 - 00000000 GlobalRouter CLOUD_AGENT INFO  DNS Unable to resolve [hac.extremecloudiq.com] hostname. (result = -31)
5520-24T-FabricEngine:1>

5520-24T-FabricEngine:1>
1 2026-11-28T15:34:34.007Z 5520-24T-FabricEngine CP1 - 0x00414601 - 00000000 GlobalRouter CLOUD_AGENT INFO  Unable to get XIQ ip/domain-name for ip server as host (CLI method)
1 2026-11-28T15:34:34.194Z 5520-24T-FabricEngine CP1 - 0x000305c2 - 00000000 GlobalRouter SW INFO Password modified for user rwa
1 2026-11-28T15:34:34.203Z 5520-24T-FabricEngine CP1 - 0x000305ca - 00000000 GlobalRouter SW INFO user rwa connected via console port

5520-24T-FabricEngine:1>


5520-24T-FabricEngine:1>

5520-24T-FabricEngine:1>
5520-24T-FabricEngine:1>1 2026-11-28T15:34:37.723Z 5520-24T-FabricEngine CP1 - 0x00414601 - 00000000 GlobalRouter CLOUD_AGENT INFO  Unable to get XIQ IP for DHCP method
1 2026-11-28T15:34:38.200Z 5520-24T-FabricEngine CP1 - 0x00414601 - 00000000 GlobalRouter CLOUD_AGENT INFO  Unable to get XIQ FQDN for DHCP method
1 2026-11-28T15:34:38.717Z 5520-24T-FabricEngine CP1 - 0x00414601 - 00000000 GlobalRouter CLOUD_AGENT INFO  Unable to get XIQ address for DHCP/DNS method
1 2026-11-28T15:34:39.383Z 5520-24T-FabricEngine CP1 - 0x00414601 - 00000000 GlobalRouter CLOUD_AGENT INFO  Unable to resolve redirector url
1 2026-11-28T15:34:39.384Z 5520-24T-FabricEngine CP1 - 0x00414601 - 00000000 GlobalRouter CLOUD_AGENT INFO  Unable to get XIQ URL for Redirector method


5520-24T-FabricEngine:1>

5520-24T-FabricEngine:1>

5520-24T-FabricEngine:1>


5520-24T-FabricEngine:1>
5520-24T-FabricEngine:1>

5520-24T-FabricEngine:1>

5520-24T-FabricEngine:1>

5520-24T-FabricEngine:1>ena
ena
c5520-24T-FabricEngine:1#on t
con t
Enter configuration commands, one per line.  End with CNTL/Z.
5520-24T-FabricEngine:1(config)#prompt node-a
prompt node-a
node-a:1(config)#
agentGoComplete Cannot open file [/intflash/reboot_reason.txt]. error code 2 [S_errno_ENOENT]


node-a:1(config)## ==========================================================================
# NEW SWITCH CONFIG - lab-a - GENERATED, REVIEW BEFORE PASTING
# From the plan: 5 link(s) from ers-1; SMLT peer lab-b
# Access ports 1/1-1/20; the last 4 are uplinks and are not touched.
#
# Contains ONLY the MLTs, the ports and the flex-UNI I-SID services.
# Not here, on purpose: everything ZTP set (domain, DNS, syslog, SSH, SNMP,
# mgmt) and the vIST / NNI uplinks.
# Apply after review: enable / configure terminal / <paste> / end
#
# UNVERIFIED - no real capture shows these yet; check them on the
# first switch before pasting the rest:
#   - 'mlt <id> encapsulation dot1q': the form a 9.4 switch prints for a tagged MLT, not yet pasted as a command
#   - LACP members join from the port side ('lacp key <id> aggregation enable', 'lacp enable'): accepted by 9.4, membership not yet seen in 'show mlt'
#
# PROBLEMS - read these first:
# [!] 1/18 (old ers-1 1/6): VLAN 695 was tagged AND the native VLAN on the old port - flexrry a c-vid and untagged traffic of one I-SID on one port. Emitted as tagged c-vid only; if the device also sends untagged frames, decide by hand
# ==========================================================================

#
# PORTS: AUTO-SENSE OFF (a factory-default switch has it on, and refuses MLT members)
#
interface GigabitEthernet 1/1
no auto-sense enable
exit
interface GigabitEthernet 1/2
no auto-sense enable
exit
interface GigabitEthernet 1/18
no auto-sense enable
exit
interface GigabitEthernet 1/19
no auto-sense enable
exit
interface GigabitEthernet 1/20
no auto-sense enable
exit

#
# MLT CONFIGURATION
#

# MLT 401 "f11" - id/name from the plan (4xx of the first port)
#   was: ers-1 MLT 1
#   carried VLAN(s): 2200
mlt 401 enable name "f11"
# members join from the port side (LACP key 401): 1/1
mlt 401 encapsulation dot1q

# MLT 402 "f12" - id/name from the plan (4xx of the first port)
#   was: ers-1 MLT 2
#   carried VLAN(s): 2200
mlt 402 enable name "f12"
mlt 402 member 1/2
mlt 402 encapsulation dot1q

#
# MLT INTERFACE CONFIGURATION
#

interface mlt 401
smlt
lacp enable key 401
flex-uni enable
exit

interface mlt 402
smlt
flex-uni enable
exit

#
# PORT CONFIGURATION - PHASE I
#

interface GigabitEthernet 1/18
encapsulation dot1q
exit

interface GigabitEthernet 1/20
encapsulation dot1q
exit

#
# PORT CONFIGURATION - PHASE II
#

# 1/1 <- ers-1 1/5 - dual-homed (MLT 1 on ers-1)
interface GigabitEthernet 1/1
lacp key 401 aggregation enable
lacp enable
no shutdown
exit

# 1/2 <- ers-1 1/7 - dual-homed (MLT 2 on ers-1)
interface GigabitEthernet 1/2
no shutdown
exit

# 1/18 <- ers-1 1/6 - single-homed
interface GigabitEthernet 1/18
default-vlan-id 0
flex-uni enable
# [!] was admin-down on the old switch
shutdown
slpp-guard enable timeout 0
spanning-tree mstp edge-port true
exit

# 1/19 <- ers-1 1/3 - single-homed
interface GigabitEthernet 1/19
default-vlan-id 0
flex-uni enable
no shutdown
slpp-guard enable timeout 0
spanning-tree mstp edge-port true
exit

# 1/20 <- ers-1 1/1 - single-homed
interface GigabitEthernet 1/20
default-vlan-id 0
name "desk-12"
flex-uni enable
no shutdown
slpp-guard enable timeout 0
spanning-tree mstp edge-port true
exit

#
# I-SID CONFIGURATION
#
# VLAN 31 on 1/19 (old ers-1 1/3): reserved estate-wide - not configured

# from the old switch / the fabric
i-sid 2500695 elan
c-vid 695 port 1/18
untagged-traffic port 1/19
untagged-traffic port 1/20
exit

# from the old switch / the fabric
i-sid 2502200 elan
c-vid 2200 mlt 401
c-vid 2200 mlt from the old switch / the fabric
i-sid 2510735 elan
c-vid 735 port 1/20
exit
# ==========================================================================
node-a:1(config)## NEW SWITCH CONFIG - lab-a - GENERATED, REVIEW BEFORE PASTING
node-a:1(config)## From the plan: 5 link(s) from ers-1; SMLT peer lab-b
node-a:1(config)## Access ports 1/1-1/20; the last 4 are uplinks and are not touched.
node-a:1(config)##
node-a:1(config)## Contains ONLY the MLTs, the ports and the flex-UNI I-SID services.
node-a:1(config)## Not here, on purpose: everything ZTP set (domain, DNS, syslog, SSH, SNMP,
node-a:1(config)## mgmt) and the vIST / NNI uplinks.
node-a:1(config)## Apply after review: enable / configure terminal / <paste> / end
node-a:1(config)##
node-a:1(config)## UNVERIFIED - no real capture shows these yet; check them on the
node-a:1(config)## first switch before pasting the rest:
node-a:1(config)#$e form a 9.4 switch prints for a tagged MLT, not yet pasted as a command        
node-a:1(config)#$ enable', 'lacp enable'): accepted by 9.4, membership not yet seen in 'show mlt'
node-a:1(config)##
node-a:1(config)## PROBLEMS - read these first:
node-a:1(config)#$ as tagged c-vid only; if the device also sends untagged frames, decide by hand 
node-a:1(config)## ==========================================================================
node-a:1(config)#
node-a:1(config)##
node-a:1(config)#$UTO-SENSE OFF (a factory-default switch has it on, and refuses MLT members)     
node-a:1(config)##
node-a:1(config)#interface GigabitEthernet 1/1
node-a:1(config-if)#no auto-sense enable
node-a:1(config-if)#exit
node-a:1(config)#interface GigabitEthernet 1/2
node-a:1(config-if)#no auto-sense enable
node-a:1(config-if)#exit
node-a:1(config)#interface GigabitEthernet 1/18
node-a:1(config-if)#no auto-sense enable
node-a:1(config-if)#exit
node-a:1(config)#interface GigabitEthernet 1/19
1 2026-11-28T15:35:09.210Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/1 entered OFF state
1 2026-11-28T15:35:09.512Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/2 entered OFF state
node-a:1(config-if)#no auto-sense enable
node-a:1(config-if)#exit
node-a:1(config)#interface GigabitEthernet 1/20
node-a:1(config-if)#no auto-sense enable
node-a:1(config-if)#exit
1 2026-11-28T15:35:09.816Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/18 entered OFF state
node-a:1(config)#
node-a:1(config)##
node-a:1(config)## MLT CONFIGURATION
node-a:1(config)##
node-a:1(config)#
1 2026-11-28T15:35:10.119Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/19 entered OFF state
1 2026-11-28T15:35:10.421Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/20 entered OFF state
node-a:1(config)## MLT 401 "f11" - id/name from the plan (4xx of the first port)
node-a:1(config)##   was: ers-1 MLT 1
node-a:1(config)##   carried VLAN(s): 2200
node-a:1(config)#mlt 401 enable name "f11"
node-a:1(config)## members join from the port side (LACP key 401): 1/1
node-a:1(config)#mlt 401 encapsulation dot1q
node-a:1(config)#
node-a:1(config)## MLT 402 "f12" - id/name from the plan (4xx of the first port)
node-a:1(config)##   was: ers-1 MLT 2
node-a:1(config)##   carried VLAN(s): 2200
node-a:1(config)#mlt 402 enable name "f12"
node-a:1(config)#mlt 402 member 1/2
node-a:1(config)#mlt 402 encapsulation dot1q
node-a:1(config)#
node-a:1(config)##
node-a:1(config)## MLT INTERFACE CONFIGURATION
node-a:1(config)##
node-a:1(config)#
node-a:1(config)#interface mlt 401
node-a:1(config-mlt)#smlt

INFO : The spanning tree protocol is disabled on the MLT port(s)
while configured with SMLT!

WARNING: If LACP is configured for SMLT, The same LACP smlt-sys-id must be configured on both sides.

node-a:1(config-mlt)#lacp enable key 401
node-a:1(config-mlt)#flex-uni enable
node-a:1(config-mlt)#exit
node-a:1(config)#
node-a:1(config)#interface mlt 402
node-a:1(config-mlt)#smlt

INFO : The spanning tree protocol is disabled on the MLT port(s)
while configured with SMLT!

WARNING: If LACP is configured for SMLT, The same LACP smlt-sys-id must be configured on both sides.

node-a:1(config-mlt)#flex-uni enable
node-a:1(config-mlt)#exit
node-a:1(config)#
node-a:1(config)##
node-a:1(config)## PORT CONFIGURATION - PHASE I
node-a:1(config)##
node-a:1(config)#
node-a:1(config)#interface GigabitEthernet 1/18
node-a:1(config-if)#encapsulation dot1q
node-a:1(config-if)#exit
node-a:1(config)#
node-a:1(config)#interface GigabitEthernet 1/20
node-a:1(config-if)#encapsulation dot1q
node-a:1(config-if)#exit
node-a:1(config)#
node-a:1(config)##
node-a:1(config)## PORT CONFIGURATION - PHASE II
node-a:1(config)##
node-a:1(config)#
node-a:1(config)## 1/1 <- ers-1 1/5 - dual-homed (MLT 1 on ers-1)
node-a:1(config)#interface GigabitEthernet 1/1
node-a:1(config-if)#lacp key 401 aggregation enable
node-a:1(config-if)#lacp enable
node-a:1(config-if)#no shutdown
node-a:1(config-if)#exit
node-a:1(config)#
node-a:1(config)## 1/2 <- ers-1 1/7 - dual-homed (MLT 2 on ers-1)
node-a:1(config)#interface GigabitEthernet 1/2
node-a:1(config-if)#no shutdown
node-a:1(config-if)#exit
node-a:1(config)#
node-a:1(config)## 1/18 <- ers-1 1/6 - single-homed
node-a:1(config)#interface GigabitEthernet 1/18
node-a:1(config-if)#default-vlan-id 0
node-a:1(config-if)#flex-uni enable
node-a:1(config-if)## [!] was admin-down on the old switch
node-a:1(config-if)#shutdown
node-a:1(config-if)#slpp-guard enable timeout 0
node-a:1(config-if)#spanning-tree mstp edge-port true

Info: Port-1/18, changing edge-port setting success

Warning: Admin Edge Port status changes will take effect
         only after the port is bounced!

node-a:1(config-if)#exit
node-a:1(config)#
node-a:1(config)## 1/19 <- ers-1 1/3 - single-homed
1 2026-11-28T15:35:17.397Z node-a CP1 - 0x0000c5e7 - 00300001.209 DYNAMIC SET GlobalRouter HW INFO Link Down(1/18)
node-a:1(config)#interface GigabitEthernet 1/19
node-a:1(config-if)#default-vlan-id 0
node-a:1(config-if)#flex-uni enable
node-a:1(config-if)#no shutdown
node-a:1(config-if)#slpp-guard enable timeout 0
1 2026-11-28T15:35:17.606Z node-a CP1 - 0x0000c5d3 - 00000000 GlobalRouter HW INFO Admin Edge Port status changes will take effect only after the port is bounced.
node-a:1(config-if)#spanning-tree mstp edge-port true

Info: Port-1/19, changing edge-port setting success

Warning: Admin Edge Port status changes will take effect
         only after the port is bounced!

node-a:1(config-if)#exit
node-a:1(config)#
node-a:1(config)## 1/20 <- ers-1 1/1 - single-homed
node-a:1(config)#interface GigabitEthernet 1/20
node-a:1(config-if)#default-vlan-id 0
node-a:1(config-if)#name "desk-12"
node-a:1(config-if)#flex-uni enable
node-a:1(config-if)#no shutdown
node-a:1(config-if)#slpp-guard enable timeout 0
1 2026-11-28T15:35:18.517Z node-a CP1 - 0x0000c5d3 - 00000000 GlobalRouter HW INFO Admin Edge Port status changes will take effect only after the port is bounced.
node-a:1(config-if)#spanning-tree mstp edge-port true

Info: Port-1/20, changing edge-port setting success

Warning: Admin Edge Port status changes will take effect
         only after the port is bounced!

node-a:1(config-if)#exit
node-a:1(config)#
node-a:1(config)##
node-a:1(config)## I-SID CONFIGURATION
node-a:1(config)##
node-a:1(config)## VLAN 31 on 1/19 (old ers-1 1/3): reserved estate-wide - not configured
node-a:1(config)#
node-a:1(config)## from the old switch / the fabric
node-a:1(config)#i-sid 2500695 elan
1 2026-11-28T15:35:19.525Z node-a CP1 - 0x0000c5d3 - 00000000 GlobalRouter HW INFO Admin Edge Port status changes will take effect only after the port is bounced.
node-a:1(elan:2500695)#c-vid 695 port 1/18
node-a:1(elan:2500695)#untagged-traffic port 1/19
node-a:1(elan:2500695)#untagged-traffic port 1/20
node-a:1(elan:2500695)#exit
node-a:1(config)#
node-a:1(config)## from the old switch / the fabric
node-a:1(config)#i-sid 2502200 elan
node-a:1(elan:2502200)#c-vid 2200 mlt 401
node-a:1(elan:2502200)#c-vid 2200 mlt 402
node-a:1(elan:2502200)#exit
node-a:1(config)#
node-a:1(config)## from the old switch / the fabric
node-a:1(config)#i-sid 2510735 elan
node-a:1(elan:2510735)#c-vid 735 port 1/20
node-a:1(elan:2510735)#exit
node-a:1(config)#

node-a:1(config)#
end
show running-config
show mlt
show lacp interface gigabitEthernet 1/1
show interfaces gigabitEthernet i-sid
show i-sid
node-a:1(config)#end
node-a:1#show running-config
Preparing to Display Configuration...
************************************************************************************
                Command Execution Time: Sat Nov 28 15:36:18 2026 UTC
************************************************************************************
#
# Sat Nov 28 15:36:18 2026 UTC
# box type             : 5520-24T-FabricEngine
# software version     : 9.4.0.0
# cli mode             : ECLI
#

#Card Info : 

#  Slot 1 : 
#       CardType          : 5520-24T-FabricEngine
#       CardDescription   : 5520-24T-FabricEngine
#       CardSerial#       : SIMF1D4-0000
#       CardPart#         : DSGDPM624
#       CardAssemblyDate  : 
#       CardHWRevision    : 1
#       CardHWConfig      : 
#       AdminStatus       : up
#       OperStatus        : up


#                   
#!end
#
config terminal

#
# BOOT CONFIGURATION
#

boot config flags advanced-feature-bandwidth-reservation vim
boot config flags sshd
#boot config sio console baud 115200 1
# end boot flags

#
# SPBM CONFIGURATION
#

spbm
spbm ethertype 0x8100

#
# CLI CONFIGURATION

#                   

prompt "node-a"
password hash sha2

#
# SYSTEM CONFIGURATION
#

no autotopology

#
# LOG CONFIGURATION
#


#
# LINK-FLAP-DETECT CONFIGURATION
#


#
# IEEE VLAN AGING CONFIGURATION

#                   


#
# ACCESS-POLICY CONFIGURATION
#

#
# SSH CONFIGURATION
#

ssh

#
# MCAST SOFTWARE FORWARDING CONFIGURATION
#


#
# SNMP V3 GLOBAL CONFIGURATION
#



#                   
# SNMP V3 GROUP MEMBERSHIP CONFIGURATION
#


#
# SNMP V3 NOTIFY FILTER CONFIGURATION
#


#
# SNMP V3 MIB VIEW CONFIGURATION
#


#
# SNMP V3 GROUP CONFIGURATION
#


#
# SNMP V3 TARGET ADDRESS CONFIGURATION
#

                    

#
# DDI CONFIGURATION
#


#
# SLOT CONFIGURATION
#


#
# MAC AGING CONFIGURATION
#


#
# SMTP CONFIGURATION
#


#

# WEB CONFIGURATION 
#



#
# GLOBAL FDB FILTER CONFIGURATION
#




#
# QOS CONFIGURATION - PHASE I 
#


#
# LACP CONFIGURATION
#


#

# VRF CONFIGURATION 
#


#
# MAINTENANCE-DOMAIN CONFIGURATION
#


#
# MAINTENANCE-ASSOCIATION CONFIGURATION
#


#
# MAINTENANCE-ENDPOINT CONFIGURATION
#


#
# PORT CHANNELIZE CONFIGURATION
#


                    
#
# PORT CONFIGURATION - PHASE I
#

interface GigabitEthernet 1/18
encapsulation dot1q

exit
interface GigabitEthernet 1/19
encapsulation dot1q

exit
interface GigabitEthernet 1/20
encapsulation dot1q

exit

#
# ISIS SPBM CONFIGURATION
#

router isis

exit                

                    
#
# ISIS SPBM IPVPN CONFIGURATION
#

#
# SPB-PIM-GW CONFIGURATION
#


#
# GLOBAL AUTO-SENSE CONFIGURATION - PHASE I
#

auto-sense auto-mlt enable

#
# MLT CONFIGURATION
#

mlt 401 enable name "f11"
mlt 402 enable name "f12"
mlt 402 member 1/2

mlt 402 encapsulation dot1q


#
# IP PREFIX LIST CONFIGURATION - GlobalRouter
#


#
# IP PREFIX LIST CONFIGURATION - VRF
#


#
# IPv6 PREFIX LIST CONFIGURATION - GlobalRouter
#


#
# IPv6 PREFIX LIST CONFIGURATION - VRF
#



#                   
# RMON CONFIGURATION
#


#
# VLAN CONFIGURATION
#

vlan members remove 1 1/1-1/26 portmember
vlan create 4048 name "onboarding-vlan" type pvlan-mstprstp 0 secondary 4049
vlan i-sid 4048 15999999

#
# MSTP CONFIGURATION
#


#
# DVR CONFIGURATION
#



#                   
# NLS CONFIGURATION
#

mgmt oob
enable
exit
mgmt vlan 4048
mac-offset 0
enable
exit
mgmt dhcp-client cycle

#
# SERVICE PROBE CONFIGURATION
#


#
# PTP CONFIGURATION
#

ptp enable

                    
#
# FHS CONFIGURATION
#


#
# MAC ACL CONFIGURATION
#


#
# IPv6 FHS ACL CONFIGURATION
#


#
# RA-GUARD CONFIGURATION
#


#
# DHCP-GUARD CONFIGURATION

#                   


#
# FHS SNOOPING CONFIGURATION
#


#
# SFLOW CONFIGURATION
#


#
# DHCP SNOOPING CONFIGURATION
#


#
# VIRTUAL IST CONFIGURATION
#



#                   
# MLT INTERFACE CONFIGURATION
#

interface mlt 401
smlt
lacp enable key 401
flex-uni enable
exit
interface mlt 402
smlt
flex-uni enable
exit

#
# PORT CONFIGURATION - PHASE II
#

interface GigabitEthernet 1/1
no shutdown
lacp key 401 aggregation enable
lacp enable
exit

interface GigabitEthernet 1/2
default-vlan-id 0
no shutdown
no spanning-tree mstp force-port-state enable
exit
interface GigabitEthernet 1/3
auto-sense enable
no shutdown
exit
interface GigabitEthernet 1/4
auto-sense enable
no shutdown
exit
interface GigabitEthernet 1/5
auto-sense enable
no shutdown
exit
interface GigabitEthernet 1/6
auto-sense enable
no shutdown
exit
interface GigabitEthernet 1/7
auto-sense enable

no shutdown         
exit
interface GigabitEthernet 1/8
auto-sense enable
no shutdown
exit
interface GigabitEthernet 1/9
auto-sense enable
no shutdown
exit
interface GigabitEthernet 1/10
auto-sense enable
no shutdown
exit
interface GigabitEthernet 1/11
auto-sense enable
no shutdown
exit
interface GigabitEthernet 1/12
auto-sense enable
no shutdown
exit
interface GigabitEthernet 1/13

auto-sense enable   
no shutdown
exit
interface GigabitEthernet 1/14
auto-sense enable
no shutdown
exit
interface GigabitEthernet 1/15
auto-sense enable
no shutdown
exit
interface GigabitEthernet 1/16
auto-sense enable
no shutdown
exit
interface GigabitEthernet 1/17
auto-sense enable
no shutdown
exit
interface GigabitEthernet 1/18
default-vlan-id 0
flex-uni enable
slpp-guard enable timeout 0

spanning-tree mstp edge-port true
no spanning-tree mstp force-port-state enable
exit
interface GigabitEthernet 1/19
default-vlan-id 0
flex-uni enable
no shutdown
slpp-guard enable timeout 0
spanning-tree mstp edge-port true
no spanning-tree mstp force-port-state enable
exit
interface GigabitEthernet 1/20
default-vlan-id 0
flex-uni enable
name "desk-12"
no shutdown
slpp-guard enable timeout 0
spanning-tree mstp edge-port true
no spanning-tree mstp force-port-state enable
exit
interface GigabitEthernet 1/21
auto-sense enable
no shutdown

exit                
interface GigabitEthernet 1/22
auto-sense enable
no shutdown
exit
interface GigabitEthernet 1/23
auto-sense enable
no shutdown
exit
interface GigabitEthernet 1/24
auto-sense enable
no shutdown
exit
interface GigabitEthernet 1/25
auto-sense enable
no shutdown
exit
interface GigabitEthernet 1/26
auto-sense enable
no shutdown
exit

#

# LINK-STATE TRACKING 
#


#
# IP CONFIGURATION
#


#
# IP AS LIST CONFIGURATION - GlobalRouter
#


#
# IP AS LIST CONFIGURATION - VRF
#


#
# IP COMMUNITY LIST CONFIGURATION - GlobalRouter
#


                    
#
# IP COMMUNITY LIST CONFIGURATION - VRF
#


#
# IP EXTENDED COMMUNITY LIST CONFIGURATION - GlobalRouter
#


#
# IP EXTENDED COMMUNITY LIST CONFIGURATION - VRF
#


#
# IP ROUTE MAP CONFIGURATION - GlobalRouter 
#


#
# IP ROUTE MAP CONFIGURATION - VRF 

#                   


#
# IP CONFIGURATION -  GlobalRouter 
#


#
# IP CONFIGURATION -  VRF 
#


#
# BFD CONFIGURATION -  GlobalRouter 
#


#
# BFD CONFIGURATION -  VRF 
#



#                   
# CIRCUITLESS IP INTERFACE CONFIGURATION - GlobalRouter
#


#
# CIRCUITLESS IP INTERFACE CONFIGURATION - VRF
#


#
# TOPOLOGY-CLIP-IP
#


#
# MSDP CONFIGURATION - GlobalRouter 
#




#

# CIRCUITLESS IPV6 INTERFACE CONFIGURATION - GlobalRouter 
#


#
# VRRP CONFIGURATION - GlobalRouter
#


#
# VRRP CONFIGURATION - VRF
#


#
# UDP FORWARDING CONFIGURATION - GlobalRouter 
#


#
# UDP FORWARDING CONFIGURATION - VRF 
#


                    
#
# UDP FORWARDING VLAN CONFIGURATION 
#


#
# DHCP CONFIGURATION - GlobalRouter 
#


#
# DHCP CONFIGURATION - VRF 
#


#
# DHCP SERVER CONFIGURATION
#


#
# RIP CONFIGURATION - GlobalRouter

#                   


#
# RIP CONFIGURATION - VRF
#


#
# RIP VLAN CONFIGURATION
#


#
# IGMP CONFIGURATION - GlobalRouter 
#


#
# IGMP CONFIGURATION - VRF 
#



#                   
# MROUTE CONFIGURATION
#


#
# MCAST RESOURCE USAGE CONFIGURATION
#


#
# MCAST RESOURCE USAGE CONFIGURATION
#


#
# TIMED PRUNE CONFIGURATION - GlobalRouter 
#


#
# TIMED PRUNE CONFIGURATION - VRF 
#

                    

#
# IPFIX CONFIGURATION
#


#
# RSMLT CONFIGURATION
#


#
# IPV6 CONFIGURATION - GlobalRouter 
#


#
# MLD CONFIGURATION - GlobalRouter 
#


#

# MROUTE6 CONFIGURATION
#


#
# ISIS CONFIGURATION
#

router isis
is-type l1
exit
router isis enable

#
# LOGICAL ISIS CONFIGURATION
#


#
# VLAN NODAL MEP/MIP CONFIGURATION
#



#                   
# QOS CONFIGURATION - PHASE II 
#

qos queue-profile 1 member add 1/1-1/26

#
# CFM CONFIGURATION - PHASE II
#

cfm spbm enable

#
# DIAG CONFIGURATION
#


#
# NTP CONFIGURATION
#

no ntp


#                   
# ES CONFIGURATION
#


#
#  OSPF CONFIGURATION - GlobalRouter 
#

router ospf
exit

#
#  OSPF CONFIGURATION - VRF 
#


#
# OSPF ACCEPT CONFIGURATION - GlobalRouter 
#


#

# OSPF ACCEPT CONFIGURATION - VRF 
#


#
# BGP CONFIGURATION - GlobalRouter
#


#
# BGP CONFIGURATION - VRF
#


#
# ISIS SPBM IPVPNV6 CONFIGURATION
#

#
# IP ISID LIST CONFIGURATION - GlobalRouter
#



#                   
# IP ISID LIST CONFIGURATION - VRF
#


#
# ISIS ACCEPT CONFIGURATION - GlobalRouter 
#


#
# ISIS ACCEPT CONFIGURATION - VRF 
#


#
# ISIS IPv6 ACCEPT CONFIGURATION - GlobalRouter 
#


#
# ISIS IPv6 ACCEPT CONFIGURATION - VRF 
#

                    

#
# IP REDISTRIBUTION CONFIGURATION - GlobalRouter 
#

router isis
exit

#
# IP REDISTRIBUTION CONFIGURATION - VRF 
#


#
# OSPF VLAN CONFIGURATION
#


#
# OSPF PORT CONFIGURATION
#


                    
#
# OSPF LOOPBACK CONFIGURATION
#


#
# RIP PORT CONFIGURATION
#


#
# IPVPN CONFIGURATION
#

#
# SLPP CONFIGURATION
#


#
# RATE LIMIT CONFIGURATION
#

                    

#
# FILTER CONFIGURATION
#


#
# APPLICATION TELEMETRY CONFIGURATION
#


#
# IPV6 TUNNEL CONFIGURATION
#


#
#  IPV6 OSPFV3 CONFIGURATION - GlobalRouter 
#


#

# IPV6 RIPng CONFIGURATION
#

router rip
exit
#
# IPV6 MGMT INTERFACE CONFIGURATION
#


#
# IPV6 STATIC ROUTE CONFIGURATION - GlobalRouter 
#

#
# IPV6 MGMT INTERFACE CONFIGURATION
#


#
# CIRCUITLESS IPV6 OSPF CONFIGURATION
#


                    
#
# IPV6 OSPF VLAN CONFIGURATION
#


#
# IPV6 OSPF PORT CONFIGURATION
#


#
# IPV6 RIP VLAN CONFIGURATION
#


#
# IPV6 RIP PORT CONFIGURATION
#


#
# IPV6 VRRP VLAN CONFIGURATION

#                   


#
# IPV6 VRRP PORT CONFIGURATION
#


#
# IPV6 NEIGHBOR CONFIGURATION - GlobalRouter 
#


#
# IPV6 STATIC ROUTE BFD CONFIGURATION - GlobalRouter
#


#
# IPV6 NEIGHBOR CONFIGURATION - VRF 
#



#                   
# IPV6 STATIC ROUTE BFD CONFIGURATION - VRF
#


#
# IPV6 DHCP CONFIGURATION - GlobalRouter
#



#
# IPV6 DHCP CONFIGURATION - VRF
#


#
# I-SID NAME CONFIGURATION
#

i-sid name 15999999 "Onboarding I-SID"

#

# I-SID CONFIGURATION
#

i-sid 2500695 elan
c-vid 695 port 1/18
untagged-traffic port 1/19-1/20
exit
i-sid 2502200 elan
c-vid 2200 mlt 401
c-vid 2200 mlt 402
exit
i-sid 2510735 elan
c-vid 735 port 1/20
exit

#
# DHCP SNOOPING BINDING CONFIGURATION
#


#
# GLOBAL AUTO-SENSE CONFIGURATION - PHASE II
#

                    
no auto-sense guest-isid enable
auto-sense onboarding i-sid 15999999

#
# VNID CONFIGURATION
#




#
# RADIUS CONFIGURATION
#


#
# TACACS CONFIGURATION
#


#
# LLDP  CONFIGURATION

#                   


#
# EAP  CONFIGURATION
#


#
# MACSEC CONFIGURATION
# 

# GLOBAL MACSec CA Configured


# GLOBAL MACsec Keychain Configured



#
# FABRIC ATTACH CONFIGURATION
#


                    
#
# ENDPOINT TRACKING CONFIGURATION
#


#
# SPB-PIM-GW CONFIGURATION
#


#
#  APPLICATION CONFIGURATION  
#






#
# IPSEC CONFIGURATION
#

                    

#
# IPSEC POLICY TABLE CONFIGURATION
#


#
# IPSEC SA TABLE CONFIGURATION
#


#
# IPSEC SA POLICY LINK TABLE CONFIGURATION
#


#
# IPV6 OSPFV3 IPSEC CONFIGURATION
#


#

# IPV6 IPSEC INTERFACE CONFIGURATION
#


#
# IP IPSEC INTERFACE CONFIGURATION
#






#
# IKE CONFIGURATION
#




#
#  SYSTEM CONFIGURATION Phase 2  
#

                    

                    
#
# ISIS MULTI-AREA CONFIGURATION
#

router isis
exit



#
# NODE ALIAS CONFIGURATION
#



end



#
# IP REDISTRIBUTE APPLY CONFIGURATIONS


#                   
#


#
# IP ECMP APPLY CONFIGURATIONS



#
# IP MULTI-AREA APPLY CONFIGURATIONS
#




#
# ISIS MULTI-AREA APPLY CONFIGURATIONS
#



node-a:1#ow interfaces gigabitEthernet i-sid
         ^
% Invalid input detected at '^' marker.
node-a:1#^[[A©
ow interfaces gigabitEthernet i-sidB)
         ^
% Invalid input detected at '^' marker.
node-a:1#

node-a:1#

node-a:1#

node-a:1#

node-a:1#

node-a:1#show interfaces gig1 2026-11-28T15:36:29.683Z node-a CP1 - 0x00088544 - 00000000 Mgmt SW INFO ZTP+ discovery started
abit1 2026-11-28T15:36:29.685Z node-a CP1 - 0x00088544 - 00000000 Mgmt SW INFO ZTP+ discovery failed -  No DNS server configured.
 i-sid 
show interfaces gigabit i-sid
************************************************************************************
                Command Execution Time: Sat Nov 28 15:36:35 2026 UTC
************************************************************************************

==================================================================================================================================
                                                          PORT Isid Info
==================================================================================================================================
                ISID                   ISID                                 ISID                                        MAC     
PORTNUM IFINDEX ID       VLANID C-VID  TYPE     ORIGIN                      NAME                             BPDU       SUNI    
----------------------------------------------------------------------------------------------------------------------------------
1/18    209     2500695  N/A    695    ELAN     C  ---  -  ---  -  -  --    ISID-2500695                                FALSE   
1/19    210     2500695  N/A    untag  ELAN     C  ---  -  ---  -  -  --    ISID-2500695                     disabled   FALSE   
1/20    211     2500695  N/A    untag  ELAN     C  ---  -  ---  -  -  --    ISID-2500695                     disabled   FALSE   
1/20    211     2510735  N/A    735    ELAN     C  ---  -  ---  -  -  --    ISID-2510735                                FALSE   
----------------------------------------------------------------------------------------------------------------------------------

4 out of 6 Total Num of i-sid endpoints displayed

ORIGIN Legend:
C: manually configured; D: discovered by FA or EPT; M: FA management; E: discovered by EAP
A: auto-sense; R: multi-area redist; RV: radius created vlan; S: static routed multicast
l: discover by local switch  r: discover by remote VIST switch
node-a:1#


#IMPORTANT NDOE: WHOLE LAB WAS KILLED, NODE A IS A FRESHLY NEW NODE WITH NO CONFIG BEFORE I STARTED TESTING. ONLY CONFIG DONE WAS "PROMPT NODE-A"
```

### R2-3. Does `show vlan basic` carry a long VLAN name whole?
Unblocks: replacing the `~`-cut name from `show vlan i-sid` with the whole one.

On any fresh node (node-c is fine):

```
configure terminal
vlan create 77 name "dc1-servers-production-backend-vlan-xxxx" type port-mstprstp 0
vlan i-sid 77 20077
end
show vlan basic
show vlan i-sid
```

Output:

```text
node-b:1(config)#
node-b:1(config)#
configure terminal
vlan create 77 name "dc1-servers-production-backend-vlan-xxxx" type port-mstprstp 0
vlan i-sid 77 20077
end
show vlan basic
show vlan i-sid
node-b:1(config)#configure terminal
Enter configuration commands, one per line.  End with CNTL/Z.
node-b:1(config)#$e 77 name "dc1-servers-production-backend-vlan-xxxx" type port-mstprstp 0       
node-b:1(config)#vlan i-sid 77 20077
node-b:1(config)#end
node-b:1#show vlan basic
************************************************************************************
                Command Execution Time: Sat Nov 28 15:38:19 2026 UTC
************************************************************************************

========================================================================================================================
                                                       Vlan Basic
========================================================================================================================
VLAN                                MSTP                                                                L3                
ID    NAME             TYPE         INST_ID PROTOCOLID   SUBNETADDR      SUBNETMASK      VRFID ORIGIN   ACCESS            
------------------------------------------------------------------------------------------------------------------------
1     Default          byPort       0       none         N/A             N/A             0     CONFIG   GlobalRouter      
77    dc1-servers-pro~ byPort       0       none         N/A             N/A             0     CONFIG   GlobalRouter      
4048  onboarding-vlan  private      0       none         N/A             N/A             0     CONFIG   GlobalRouter      
4051  VLAN-4051        spbm-bvlan   62      none         N/A             N/A             0     ZTF      GlobalRouter      
4052  VLAN-4052        spbm-bvlan   62      none         N/A             N/A             0     ZTF      GlobalRouter      

All 5 out of 5 Total Num of Vlans displayed

node-b:1#
```

---

## B — ERS / BOSS, from work (real gear)

### B1. One ERS that is part of an IST pair, with a server that uses LACP or SMLT
Unblocks: idea 3 / review finding 2 (LACP, SMLT/SLT and IST on ERS). This is
`OPEN-QUESTIONS` C3, plus the commands the ERS side does not read today.

```
show sys-info
show running-config
show interfaces
show interfaces names
show vlan
show mlt
show ist
show smlt
show slt
show lacp aggr
show lacp port
show lldp neighbor
show mac-address-table
```

Ideally the IST peer as well (same commands), so an SMLT pair can be matched
across both. Also type `q` and Enter at the ERS prompt and note what happens
(finding 7, the ERS side).

### B2. A standalone ERS access switch with LACP towards a server (if B1 has none)
Same commands as B1.

---

## C — company outputs and standards (needs work)

### C1. A new Fabric Engine switch, fresh from your ZTP
Unblocks: idea 7 (baseline check) and finding 4. The lab node in A3 is
*factory* default, which may differ from what your ZTP leaves behind.

```
show running-config
show sys-info
show interfaces gigabitEthernet state
show isis interface
show interfaces gigabitEthernet auto-sense
```

### C2. A finished production leaf with an LACP server MLT
Unblocks: finding 3 as your company configures it (A2 shows the syntax; C2 shows
your standard): `show running-config` — the MLT, port and I-SID sections are
enough — plus `show lacp`.

### C3. AixBOMS export (`OPEN-QUESTIONS` R13–R17)
Unblocks: idea 8 (importer). One switch or one rack, CSV **and** Excel, the same
switch as B1 if possible.

### C4. Standards to confirm
| # | Question | Unblocks |
|---|---|---|
| C4.1 | Does ZTP set `lacp smlt-sys-id` (and the vIST) on new pairs, or is that by hand? A 9.4 switch warns on every `smlt`: "the same LACP smlt-sys-id must be configured on both sides". | whether the new-switch config must set or check it |
| C4.2 | Does your ZTP leave access ports in **auto-sense**, or turn it off? (Factory default: on, every port - the generated config now turns it off per port either way.) | whether `--preflight` should expect it |
| C4.3 | An I-SID the DvR controllers attach to a VLAN that does **not** follow the 250/251/270/271/299 convention: reuse it, or stop and ask? (Today: reused and now marked `[!]`.) | finding 6 |
| C4.4 | ERS servers with LACP: is the **LACP key** = an MLT id on ERS, or free-form? | idea 3 |
| C4.5 | Old-switch snapshots: how many days before the window is the plan made, and is a fresh read on the night allowed? | idea 6 (changes since the plan) |
| C4.6 | Still open from round 2: R6 (downstream switches), R19 (paper or tablet, language), R20 (how many real migrations so far). | prioritising |
