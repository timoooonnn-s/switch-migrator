# Round 4b (2026-11-29), R4-1..R4-3 as pasted, verbatim

### Round 4 (2026-11-29) - what it settled so far

Kept verbatim in `tests/fixtures/voss_94_lab3/round4_transcript.md`.

| Request | Result | What changed |
|---|---|---|
| R4-1 steps 1-2, manual fabric | `no auto-sense enable` on every port leaves auto-sense's fabric half there: IS-IS on, a **dynamic** SPBM instance 1 and **dynamic** B-VLANs 4051/4052 (`vlan create`: "already in use"). With IS-IS on, `spbm 1`, `nick-name`, `is-type` are refused ("runtime change not allowed"); `b-vid` is refused while the instance is dynamic. node-a came up on the dynamic B-VLANs; node-b's `spbm 1` (IS-IS off) made the instance manual and (most likely) dropped the dynamic B-VLANs, so `router isis enable` failed: "Vlan does not exist". `no router isis enable` + `y` pasted works; `router isis enable` asked nothing here | Steps 1-2 rewritten: IS-IS off, `spbm 1`, then the B-VLANs, then the rest - one paste |

Only the lab is affected: a DC switch after ZTP keeps the manual fabric ZTP
built. Nothing in the tool changes.

### R4-1. Where flex-UNI MACs are learned — **highest priority**
Unblocks: verification and the MAC check on the new switches (idea 1).

Topology - two fresh FE nodes, two VPCS, plus the two LACP links for R4-2:

```
node-a 1/1  <--->  node-b 1/1      (fabric link, configured by hand)
node-a 1/2  <--->  VPCS-1
node-b 1/2  <--->  VPCS-2
node-a 1/3  <--->  node-b 1/3      (R4-2)
node-a 1/4  <--->  node-b 1/4      (R4-2)
```

**Fresh nodes again** (node-a and node-b as they are now can't be repaired
by a paste; restart both).

**1+2. Like a DC switch after ZTP, fabric by hand.** One paste per node; the
`y` after `no router isis enable` is the answer to its y/n question, so paste
it with the rest. On node-b change two lines (`prompt node-b`,
nick-name `0.00.22`):

```
enable
configure terminal
prompt node-a
interface gigabitEthernet 1/1-1/26
no auto-sense enable
exit
no router isis enable
y
router isis
spbm 1
exit
show vlan basic
vlan create 4051 name "bvlan-1" type spbm-bvlan
vlan create 4052 name "bvlan-2" type spbm-bvlan
spbm
spbm ethertype 0x8100
router isis
spbm 1 nick-name 0.00.21
spbm 1 b-vid 4051-4052 primary 4051
is-type l1
manual-area 49.0001
exit
interface gigabitEthernet 1/1
encapsulation dot1q
isis
isis spbm 1
isis enable
no shutdown
exit
router isis enable
```

Why this order (from your first attempt, below): auto-sense leaves a
*dynamic* SPBM instance and dynamic B-VLANs 4051/4052 behind, and IS-IS still
running. While IS-IS runs, `spbm 1`, `nick-name` and `is-type` are refused.
`spbm 1` typed with IS-IS off turns the instance manual and, by all signs,
**drops the dynamic B-VLANs** - that is why node-b's `router isis enable` said "Vlan does
not exist": its `vlan create` had come before and been refused as "already in
use". So: IS-IS off, `spbm 1`, then create the B-VLANs, then the rest, and
`router isis enable` last. The `show vlan basic` in the middle shows whether
4051/4052 are gone at that point.

If `router isis enable` asks y/n, answer `y`. When both nodes are done, wait
a minute; on node-a:

```
show isis adjacencies
show isis spbm
show isis manual-area
```

Output (both pastes and the shows):

```text
5520-24T-FabricEngine:1>
5520-24T-FabricEngine:1>
enable
configure terminal
prompt node-a
interface gigabitEthernet 1/1-1/26
no auto-sense enable
exit
no router isis enable
y
router isis
spbm 1
exit
show vlan basic
vlan create 4051 name "bvlan-1" type spbm-bvlan
vlan create 4052 name "bvlan-2" type spbm-bvlan
spbm
spbm ethertype 0x8100
router isis
spbm 1 nick-name 0.00.21
spbm 1 b-vid 4051-4052 primary 4051
is-type l1
manual-area 49.0001
exit
interface gigabitEthernet 1/1
encapsulation dot1q
isis
isis spbm 1
isis enable
no shutdown
exit
router isis enable
5520-24T-FabricEngine:1>enable
5520-24T-FabricEngine:1#configure terminal
Enter configuration commands, one per line.  End with CNTL/Z.
5520-24T-FabricEngine:1(config)#prompt node-a
node-a:1(config)#interface gigabitEthernet 1/1-1/26
node-a:1(config-if)#no auto-sense enable
node-a:1(config-if)#exit
node-a:1(config)#no router isis enable
WARNING:Disable ISIS will cause traffic disruption
Do you want to continue (y/n) ? y
node-a:1(config)#router isis
node-a:1(config-isis)#spbm 1
1 2026-11-29T14:02:13.076Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/1 entered OFF state
1 2026-11-29T14:02:13.085Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/2 entered OFF state
1 2026-11-29T14:02:13.086Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/3 entered OFF state
1 2026-11-29T14:02:13.090Z node-a CP1 - 0x00064708 - 01900005 DYNAMIC SET GlobalRouter MLT WARNING MLT 512 is OPERATIONAL DOWN
1 2026-11-29T14:02:13.092Z node-a CP1 - 0x00004726 - 00000000 GlobalRouter SNMP INFO SPBM detected adj DOWN on Mlt512 , neighbor 0c22.ce9d.0084 (5520-24T-FabricEngine)
1 2026-11-29T14:02:13.107Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/4 entered OFF state
1 2026-11-29T14:02:13.145Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/5 entered OFF state
1 2026-11-29T14:02:13.150Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/6 entered OFF state
1 2026-11-29T14:02:13.151Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/7 entered OFF state
1 2026-11-29T14:02:13.153Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/8 entered OFF state
1 2026-11-29T14:02:13.155Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/9 entered OFF state
1 2026-11-29T14:02:13.155Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/10 entered OFF state
1 2026-11-29T14:02:13.155Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/11 entered OFF state
1 2026-11-29T14:02:13.156Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/12 entered OFF state
1 2026-11-29T14:02:13.156Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/13 entered OFF state
1 2026-11-29T14:02:13.156Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/14 entered OFF state
1 2026-11-29T14:02:13.156Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/15 entered OFF state
1 2026-11-29T14:02:13.156Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/16 entered OFF state
1 2026-11-29T14:02:13.156Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/17 entered OFF state
1 2026-11-29T14:02:13.157Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/18 entered OFF state
1 2026-11-29T14:02:13.157Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/19 entered OFF state
1 2026-11-29T14:02:13.157Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/20 entered OFF state
1 2026-11-29T14:02:13.157Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/21 entered OFF state
1 2026-11-29T14:02:13.157Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/22 entered OFF state
1 2026-11-29T14:02:13.157Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/23 entered OFF state
1 2026-11-29T14:02:13.157Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/24 entered OFF state
1 2026-11-29T14:02:13.157Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/25 entered OFF state
1 2026-11-29T14:02:13.157Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/26 entered OFF state
node-a:1(config-isis)#exit
node-a:1(config)#show vlan basic
************************************************************************************
                Command Execution Time: Sun Nov 29 14:02:13 2026 UTC
************************************************************************************

========================================================================================================================
                                                       Vlan Basic
========================================================================================================================
VLAN                                MSTP                                                                L3                
ID    NAME             TYPE         INST_ID PROTOCOLID   SUBNETADDR      SUBNETMASK      VRFID ORIGIN   ACCESS            
------------------------------------------------------------------------------------------------------------------------
1     Default          byPort       0       none         N/A             N/A             0     CONFIG   GlobalRouter      
4048  onboarding-vlan  private      0       none         N/A             N/A             0     CONFIG   GlobalRouter      

All 2 out of 2 Total Num of Vlans displayed

node-a:1(config)#vlan create 4051 name "bvlan-1" type spbm-bvlan

Error: Associate VLAN to SPBM instance before create the VLAN

node-a:1(config)#vlan create 4052 name "bvlan-2" type spbm-bvlan

Error: Associate VLAN to SPBM instance before create the VLAN

node-a:1(config)#spbm
1 2026-11-29T14:02:13.361Z node-a CP1 - 0x00374589 - 00000000 GlobalRouter FA INFO Fabric Attach Assignments will be rejected since ISIS is disabled.
1 2026-11-29T14:02:13.411Z node-a CP1 - 0x001dc709 - 00000000 GlobalRouter ISIS INFO ISIS has been brought down by administrator
node-a:1(config)#spbm ethertype 0x8100
node-a:1(config)#router isis
node-a:1(config-isis)#spbm 1 nick-name 0.00.21
node-a:1(config-isis)#spbm 1 b-vid 4051-4052 primary 4051
node-a:1(config-isis)#is-type l1
node-a:1(config-isis)#manual-area 49.0001
node-a:1(config-isis)#exit
node-a:1(config)#interface gigabitEthernet 1/1
node-a:1(config-if)#encapsulation dot1q
1 2026-11-29T14:02:14.505Z node-a CP1 - 0x003dc604 - 00000000 GlobalRouter NICKNAME_SERVER INFO Dynamic nickname client disabled
node-a:1(config-if)#isis
node-a:1(config-if)#isis spbm 1
node-a:1(config-if)#isis enable
node-a:1(config-if)#no shutdown
node-a:1(config-if)#exit
node-a:1(config)#
router isis enable

Error: Vlan does not exist. The SPBM Vlan must exist before assigning to a SPBM instance.

node-a:1(config)#show vlan basic
show vlan basic
************************************************************************************
                Command Execution Time: Sun Nov 29 14:02:23 2026 UTC
************************************************************************************

========================================================================================================================
                                                       Vlan Basic
========================================================================================================================
VLAN                                MSTP                                                                L3                
ID    NAME             TYPE         INST_ID PROTOCOLID   SUBNETADDR      SUBNETMASK      VRFID ORIGIN   ACCESS            
------------------------------------------------------------------------------------------------------------------------
1     Default          byPort       0       none         N/A             N/A             0     CONFIG   GlobalRouter      
4048  onboarding-vlan  private      0       none         N/A             N/A             0     CONFIG   GlobalRouter      

All 2 out of 2 Total Num of Vlans displayed

node-a:1(config)#1 2026-11-29T14:02:24.223Z node-a CP1 - 0x000045e6 - 00400006 DYNAMIC SET GlobalRouter SNMP WARNING Sending Warm-Start Trap


node-a:1(config)#

5520-24T-FabricEngine:1>
1 2026-11-29T14:03:37.779Z 5520-24T-FabricEngine CP1 - 0x000305ca - 00000000 GlobalRouter SW INFO user rwa connected via con
sole port
5520-24T-FabricEngine:1>

5520-24T-FabricEngine:1>
5520-24T-FabricEngine:1>

5520-24T-FabricEngine:1>

5520-24T-FabricEngine:1>

5520-24T-FabricEngine:1>


5520-24T-FabricEngine:1>

5520-24T-FabricEngine:1>

5520-24T-FabricEngine:1>

5520-24T-FabricEngine:1>


5520-24T-FabricEngine:1>
5520-24T-FabricEngine:1>
5520-24T-FabricEngine:1>
# node b
enable
configure terminal
prompt node-b
interface gigabitEthernet 1/1-1/26
no auto-sense enable
exit
no router isis enable
y
router isis
spbm 1
exit
show vlan basic
vlan create 4051 name "bvlan-1" type spbm-bvlan
vlan create 4052 name "bvlan-2" type spbm-bvlan
spbm
spbm ethertype 0x8100
router isis
spbm 1 nick-name 0.00.22
spbm 1 b-vid 4051-4052 primary 4051
is-type l1
manual-area 49.0001
exit
interface gigabitEthernet 1/1
encapsulation dot1q
isis
isis spbm 1
isis enable
no shutdown
exit
router isis enable


5520-24T-FabricEngine:1># node b
5520-24T-FabricEngine:1>enable
5520-24T-FabricEngine:1#configure terminal
Enter configuration commands, one per line.  End with CNTL/Z.
5520-24T-FabricEngine:1(config)#prompt node-b
node-b:1(config)#interface gigabitEthernet 1/1-1/26
node-b:1(config-if)#no auto-sense enable
node-b:1(config-if)#exit
node-b:1(config)#no router isis enable
WARNING:Disable ISIS will cause traffic disruption
Do you want to continue (y/n) ? y
node-b:1(config)#router isis
node-b:1(config-isis)#spbm 1
1 2026-11-29T14:03:44.849Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/1 entered OFF state
1 2026-11-29T14:03:44.850Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/2 entered OFF state
1 2026-11-29T14:03:44.851Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/3 entered OFF state
1 2026-11-29T14:03:44.851Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/4 entered OFF state
1 2026-11-29T14:03:44.851Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/5 entered OFF state
1 2026-11-29T14:03:44.851Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/6 entered OFF state
1 2026-11-29T14:03:44.851Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/7 entered OFF state
1 2026-11-29T14:03:44.851Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/8 entered OFF state
1 2026-11-29T14:03:44.851Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/9 entered OFF state
1 2026-11-29T14:03:44.851Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/10 entered OFF state
1 2026-11-29T14:03:44.851Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/11 entered OFF state
1 2026-11-29T14:03:44.851Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/12 entered OFF state
1 2026-11-29T14:03:44.852Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/13 entered OFF state
1 2026-11-29T14:03:44.852Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/14 entered OFF state
1 2026-11-29T14:03:44.852Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/15 entered OFF state
1 2026-11-29T14:03:44.852Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/16 entered OFF state
1 2026-11-29T14:03:44.852Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/17 entered OFF state
1 2026-11-29T14:03:44.852Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/18 entered OFF state
1 2026-11-29T14:03:44.852Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/19 entered OFF state
1 2026-11-29T14:03:44.852Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/20 entered OFF state
1 2026-11-29T14:03:44.852Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/21 entered OFF state
1 2026-11-29T14:03:44.852Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/22 entered OFF state
1 2026-11-29T14:03:44.852Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/23 entered OFF state
1 2026-11-29T14:03:44.852Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/24 entered OFF state
1 2026-11-29T14:03:44.852Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/25 entered OFF state
1 2026-11-29T14:03:44.852Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/26 entered OFF state
node-b:1(config-isis)#exit
node-b:1(config)#show vlan basic
************************************************************************************
                Command Execution Time: Sun Nov 29 14:03:45 2026 UTC
************************************************************************************

========================================================================================================================
                                                       Vlan Basic
========================================================================================================================
VLAN                                MSTP                                                                L3                
ID    NAME             TYPE         INST_ID PROTOCOLID   SUBNETADDR      SUBNETMASK      VRFID ORIGIN   ACCESS            
------------------------------------------------------------------------------------------------------------------------
1     Default          byPort       0       none         N/A             N/A             0     CONFIG   GlobalRouter      
4048  onboarding-vlan  private      0       none         N/A             N/A             0     CONFIG   GlobalRouter      

All 2 out of 2 Total Num of Vlans displayed

node-b:1(config)#vlan create 4051 name "bvlan-1" type spbm-bvlan

Error: Associate VLAN to SPBM instance before create the VLAN

node-b:1(config)#vlan create 4052 name "bvlan-2" type spbm-bvlan

Error: Associate VLAN to SPBM instance before create the VLAN

node-b:1(config)#spbm
1 2026-11-29T14:03:45.064Z node-b CP1 - 0x00374589 - 00000000 GlobalRouter FA INFO Fabric Attach Assignments will be rejected since ISIS is disabled.
1 2026-11-29T14:03:45.079Z node-b CP1 - 0x001dc709 - 00000000 GlobalRouter ISIS INFO ISIS has been brought down by administrator
node-b:1(config)#spbm ethertype 0x8100
node-b:1(config)#router isis
node-b:1(config-isis)#spbm 1 nick-name 0.00.22
node-b:1(config-isis)#spbm 1 b-vid 4051-4052 primary 4051
node-b:1(config-isis)#is-type l1
1 2026-11-29T14:03:45.601Z node-b CP1 - 0x000145e5 - 00500001 DYNAMIC SET GlobalRouter BRIDGE INFO New MSTP CIST Root 0x0c0354360000 for instance 0
node-b:1(config-isis)#manual-area 49.0001
node-b:1(config-isis)#exit
node-b:1(config)#interface gigabitEthernet 1/1
node-b:1(config-if)#encapsulation dot1q
node-b:1(config-if)#isis
1 2026-11-29T14:03:46.191Z node-b CP1 - 0x003dc604 - 00000000 GlobalRouter NICKNAME_SERVER INFO Dynamic nickname client disabled
node-b:1(config-if)#isis spbm 1
node-b:1(config-if)#isis enable
node-b:1(config-if)#no shutdown
node-b:1(config-if)#exit
node-b:1(config)#router isis enable

Error: Vlan does not exist. The SPBM Vlan must exist before assigning to a SPBM instance.

node-b:1(config)#
node-b:1(config)#

1 2026-11-29T14:03:47.606Z node-b CP1 - 0x000145f2 - 00000000 GlobalRouter BRIDGE WARNING Spanning Tree: Port 1/3 - Received 2 TCs in 1 minute(s)
1 2026-11-29T14:03:47.606Z node-b CP1 - 0x000145f2 - 00000000 GlobalRouter BRIDGE WARNING Spanning Tree: Port 1/4 - Received 2 TCs in 1 minute(s)
node-b:1(config)#show vlan basic
show vlan basic
************************************************************************************
                Command Execution Time: Sun Nov 29 14:03:50 2026 UTC
************************************************************************************

========================================================================================================================
                                                       Vlan Basic
========================================================================================================================
VLAN                                MSTP                                                                L3                
ID    NAME             TYPE         INST_ID PROTOCOLID   SUBNETADDR      SUBNETMASK      VRFID ORIGIN   ACCESS            
------------------------------------------------------------------------------------------------------------------------
1     Default          byPort       0       none         N/A             N/A             0     CONFIG   GlobalRouter      
4048  onboarding-vlan  private      0       none         N/A             N/A             0     CONFIG   GlobalRouter      

All 2 out of 2 Total Num of Vlans displayed

node-b:1(config)#1 20

node-b:1(config)#show isis adj
show isis adj
************************************************************************************
                Command Execution Time: Sun Nov 29 14:04:18 2026 UTC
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

node-b:1(config)#

node-b:1(config)#

node-b:1(config)#

node-b:1(config)#

node-b:1(config)#

node-b:1(config)#show lldp n s
show lldp n s
************************************************************************************
                Command Execution Time: Sun Nov 29 14:04:22 2026 UTC
************************************************************************************

==========================================================================================================================================================================
                                                                          LLDP Neighbor Summary
==========================================================================================================================================================================
LOCAL          IP/IPv6                                  CHASSIS            REMOTE  
PORT    PROT   ADDR                                     ID                 PORT    SYSNAME                    SYSDESCR                                                    
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------
1/1     LLDP   169.254.54.1                             0c:03:54:36:00:00  1/1     node-a                    5520-24T-FabricEngine (9.4.0.0)                             
1/3     LLDP   169.254.54.1                             0c:03:54:36:00:00  1/3     node-a                    5520-24T-FabricEngine (9.4.0.0)                             
1/4     LLDP   169.254.54.1                             0c:03:54:36:00:00  1/4     node-a                    5520-24T-FabricEngine (9.4.0.0)                             
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------
Total Neighbors : 3
node-b:1(config)#

node-b:1(config)#

node-b:1(config)#

node-b:1(config)#term more dis
term more dis
node-b:1(config)#show run verbose
show run verbose
************************************************************************************
                Command Execution Time: Sun Nov 29 14:04:41 2026 UTC
************************************************************************************
Preparing to Display Configuration...
#
# Sun Nov 29 14:04:41 2026 UTC
# box type             : 5520-24T-FabricEngine
# software version     : 9.4.0.0
# cli mode             : ECLI
#

#Card Info : 

#  Slot 1 : 
#       CardType          : 5520-24T-FabricEngine
#       CardDescription   : 5520-24T-FabricEngine
#       CardSerial#       : SIMCE9D-0000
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
no boot config flags hsecure
no boot config flags block-snmp
no boot config flags debug-config
no boot config flags debugmode
no boot config flags dvr-leaf-mode
no boot config flags enhancedsecure-mode
no boot config flags ftpd
no boot config flags ipv6-egress-filter
no boot config flags ipv6-mode
no boot config flags flow-control-mode
boot config flags logging
no boot config flags nni-mstp
boot config flags syslog-rfc5424-format 
boot config flags reboot
no boot config flags rlogind
boot config flags spanning-tree-mode mstp
boot config flags spbm-config-mode
boot config flags sshd
no boot config flags telnetd
no boot config flags tftpd
no boot config flags trace-logging
no boot config flags urpf-mode
boot config flags verify-config
no boot config flags vrf-scaling
#boot config sio console baud 115200 1
boot config logfile 100 1024 90
no boot config host tftp-hash
boot config host tftp-rexmit 2
boot config host tftp-timeout 6
boot config host user ""
# end boot flags

#
# SPBM CONFIGURATION
#

spbm
spbm ethertype 0x8100
spbm nick-name server prefix A.00.00

#
# CLI CONFIGURATION
#

telnet-access sessions 8
cli timeout 900
prompt "node-b"
default login-message 
banner static
no banner displaymotd 
default passwordprompt 
password hash sha2
password aging-time day 90
password min-passwd-len 10
password password-history 3
password default-lockout-time 60
password default-lockout-retries 3
clilog enable
snmplog enable
auto-recover-delay 30

#
# CLOCK TIME-ZONE CONFIGURATION 
#

clock time-zone UTC 

#
# SYSTEM CONFIGURATION
#

no sys prototype enable
no ip mroute stream-limit
no portlock
no autotopology
sys mtu 1950
sys msg-control action suppress-msg
sys msg-control control-interval 5
sys msg-control max-msg-num 5
no sys force-topology-ip-flag
no sys security-console
udp checksum
sys opresetthreshold 20
sys default-ping-context grt
sys control tcp-timestamp
sys control tcp-keepalive-time 60
sys control tcp-keepalive-interval 10
sys control tcp-keepalive-probes 5
default sys control tcp-mtu-probing
default sys control tcp-base-mss
sys control virtual-ist mac-move-protection
no sys locator-led
no sys priv-exec-password
syslog max-hosts 5
syslog tls-min-ver tlsv11
syslog enable

#
# LOG CONFIGURATION
#

logging transferFile 1 address 0.0.0.0
logging transferFile 2 address 0.0.0.0
logging transferFile 3 address 0.0.0.0
logging transferFile 4 address 0.0.0.0
logging transferFile 5 address 0.0.0.0
logging transferFile 6 address 0.0.0.0
logging transferFile 7 address 0.0.0.0
logging transferFile 8 address 0.0.0.0
logging transferFile 9 address 0.0.0.0
logging transferFile 10 address 0.0.0.0
logging transferFile 1 filename-prefix log
logging transferFile 2 filename-prefix log
logging transferFile 3 filename-prefix log
logging transferFile 4 filename-prefix log
logging transferFile 5 filename-prefix log
logging transferFile 6 filename-prefix log
logging transferFile 7 filename-prefix log
logging transferFile 8 filename-prefix log
logging transferFile 9 filename-prefix log
logging transferFile 10 filename-prefix log

#
# LINK-FLAP-DETECT CONFIGURATION
#

link-flap-detect auto-port-down
link-flap-detect frequency 20
link-flap-detect interval 60
link-flap-detect send-trap

#
# IEEE VLAN AGING CONFIGURATION
#

sys ieee-vlan-discard-record-aging aging-time 3600
sys ieee-vlan-discard-record-aging enable

#
# ACCESS-POLICY CONFIGURATION
#

no access-policy
access-policy 1 enable
access-policy 1 mode allow
access-policy 1 precedence 128
access-policy 1 accesslevel ro
no access-policy 1 access-strict
access-policy 1 http ssh telnet ftp
no access-policy 1 snmpv3
no access-policy 1 tftp
access-policy by-mac action allow
#
# SSH CONFIGURATION
#

ssh max-sessions 4
ssh port 22
ssh timeout 60
ssh version v2only 
ssh dsa-auth
ssh pass-auth
ssh rsa-auth
no ssh keyboard-interactive-auth
ssh x509v3-auth enable
no ssh x509v3-auth username overwrite
no ssh x509v3-auth username strip-domain
no ssh x509v3-auth username use-domain
ssh x509v3-auth revocation-check-method ocsp
no ssh x509v3-auth ca-name
no ssh x509v3-auth cert-subject-name
ssh sftp enable
ssh authentication-type aead-aes-128-gcm-ssh aead-aes-256-gcm-ssh hmac-sha1 hmac-sha2-256 
ssh encryption-type 3des-cbc aead-aes-128-gcm-ssh aead-aes-256-gcm-ssh aes128-cbc aes128-ctr aes192-cbc aes192-ctr aes256-cbc aes256-ctr blowfish-cbc rijndael128-cbc rijndael192-cbc 
ssh key-exchange-method diffie-hellman-group-exchange-sha256 diffie-hellman-group14-sha1 diffie-hellman-group14-sha256 diffie-hellman-group16-sha512 diffie-hellman-group18-sha512 
ssh
ssh client enable

#
# MCAST SOFTWARE FORWARDING CONFIGURATION
#

no multicast software-forwarding

#
# SNMP V3 GLOBAL CONFIGURATION
#

snmp-server contact "http://www.extremenetworks.com/contact/"
snmp-server location ""

#
# SNMP V3 GROUP MEMBERSHIP CONFIGURATION
#


#
# SNMP V3 NOTIFY FILTER CONFIGURATION
#


#
# SNMP V3 MIB VIEW CONFIGURATION
#

snmp-server view "isis" 1.3.6.1.3.37.1.1.2 
snmp-server view "isis" 1.3.6.1.3.37.1.1.3 
snmp-server view "isis" 1.3.6.1.3.37.1.3.2 
snmp-server view "isis" 1.3.6.1.3.37.1.4.1 
snmp-server view "isis" 1.3.6.1.3.37.1.5.1 
snmp-server view "isis" 1.3.6.1.3.37.1.5.2 
snmp-server view "isis" 1.3.6.1.3.37.1.5.3 
snmp-server view "isis" 1.3.6.1.3.37.1.6.1 
snmp-server view "isis" 1.3.6.1.3.37.1.6.3 
snmp-server view "isis" 1.3.6.1.3.37.1.9.1 
snmp-server view "isis" 1.3.6.1.3.37.1.9.2 
snmp-server view "isis" 1.3.6.1.3.37.1.1.1.3 
snmp-server view "isis" 1.3.6.1.3.37.1.1.1.8 
snmp-server view "isis" 1.3.6.1.4.1.2272.1.8.35 
snmp-server view "isis" 1.3.6.1.4.1.2272.1.14.23 
snmp-server view "isis" 1.3.6.1.4.1.2272.1.63.2 
snmp-server view "isis" 1.3.6.1.4.1.2272.1.63.3 
snmp-server view "isis" 1.3.6.1.4.1.2272.1.63.4 
snmp-server view "isis" 1.3.6.1.4.1.2272.1.63.5 
snmp-server view "isis" 1.3.6.1.4.1.2272.1.63.10 
snmp-server view "isis" 1.3.6.1.4.1.2272.1.63.11 
snmp-server view "isis" 1.3.6.1.4.1.2272.1.63.13 
snmp-server view "isis" 1.3.6.1.4.1.2272.1.63.14 
snmp-server view "isis" 1.3.6.1.4.1.2272.1.63.15 
snmp-server view "isis" 1.3.6.1.4.1.2272.1.63.21 
snmp-server view "isis" 1.3.6.1.4.1.2272.1.63.23 
snmp-server view "isis" 1.3.6.1.4.1.2272.1.63.24 
snmp-server view "isis" 1.3.6.1.4.1.2272.1.219.5 
snmp-server view "isis" 1.3.6.1.4.1.2272.1.219.7 
snmp-server view "isis" 1.3.6.1.4.1.2272.1.219.8 
snmp-server view "isis" 1.3.6.1.4.1.2272.1.219.9 
snmp-server view "isis" 1.3.6.1.4.1.2272.1.219.10 
snmp-server view "isis" 1.3.6.1.4.1.2272.1.63.1.24 
snmp-server view "isis" 1.3.6.1.4.1.2272.1.63.1.31 
snmp-server view "isis" 1.3.6.1.4.1.2272.1.63.29.1 
snmp-server view "isis" 1.3.6.1.4.1.2272.1.63.29.2.1 
snmp-server view "isis" 1.3.6.1.4.1.2272.1.63.29.2.5 

#
# SNMP V3 GROUP CONFIGURATION
#


#
# SNMP V3 TARGET ADDRESS CONFIGURATION
#


#
# DDI CONFIGURATION
#

no pluggable-optical-module ddm-alarm-portdown
no pluggable-optical-module ddm-monitor
pluggable-optical-module ddm-monitor-interval 5
pluggable-optical-module ddm-traps-send

#
# SLOT CONFIGURATION
#


#
# MAC AGING CONFIGURATION
#

mac-address-table aging-time 300


#
# SMTP CONFIGURATION
#

smtp sender-email "node-b@default.com"
smtp domain-name "VSP mailer"
smtp port 25
smtp status-send-timer 0
no smtp enable

#
# WEB CONFIGURATION
#

web-server password min-passwd-len 8
web-server tls-min-ver tlsv12
no web-server enable
web-server secure-only
no web-server read-only-user enable
web-server ssl-renegotiation
web-server def-display-rows 30 http-port 80 https-port 443 inactivity-timeout 900


#
# GLOBAL FDB FILTER CONFIGURATION
#




#
# QOS CONFIGURATION - PHASE I 
#


#
# LACP CONFIGURATION
#

no vlacp enable
vlacp sequence-num
lacp aggr-wait-time 2000 system-priority 32768 fast-periodic-time 1000 slow-periodic-time 30000 timeout-scale 3
no lacp enable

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

interface GigabitEthernet 1/25
no channelize enable
exit

interface GigabitEthernet 1/26
no channelize enable
exit


#
# PORT CONFIGURATION - PHASE I
#

interface GigabitEthernet 1/1
encapsulation dot1q
no spoof-detect enable
no private-vlan
exit
interface GigabitEthernet 1/2
no encapsulation dot1q
no spoof-detect enable
no private-vlan
exit
interface GigabitEthernet 1/3
no encapsulation dot1q
no spoof-detect enable
no private-vlan
exit
interface GigabitEthernet 1/4
no encapsulation dot1q
no spoof-detect enable
no private-vlan
exit
interface GigabitEthernet 1/5
no encapsulation dot1q
no spoof-detect enable
no private-vlan
exit
interface GigabitEthernet 1/6
no encapsulation dot1q
no spoof-detect enable
no private-vlan
exit
interface GigabitEthernet 1/7
no encapsulation dot1q
no spoof-detect enable
no private-vlan
exit
interface GigabitEthernet 1/8
no encapsulation dot1q
no spoof-detect enable
no private-vlan
exit
interface GigabitEthernet 1/9
no encapsulation dot1q
no spoof-detect enable
no private-vlan
exit
interface GigabitEthernet 1/10
no encapsulation dot1q
no spoof-detect enable
no private-vlan
exit
interface GigabitEthernet 1/11
no encapsulation dot1q
no spoof-detect enable
no private-vlan
exit
interface GigabitEthernet 1/12
no encapsulation dot1q
no spoof-detect enable
no private-vlan
exit
interface GigabitEthernet 1/13
no encapsulation dot1q
no spoof-detect enable
no private-vlan
exit
interface GigabitEthernet 1/14
no encapsulation dot1q
no spoof-detect enable
no private-vlan
exit
interface GigabitEthernet 1/15
no encapsulation dot1q
no spoof-detect enable
no private-vlan
exit
interface GigabitEthernet 1/16
no encapsulation dot1q
no spoof-detect enable
no private-vlan
exit
interface GigabitEthernet 1/17
no encapsulation dot1q
no spoof-detect enable
no private-vlan
exit
interface GigabitEthernet 1/18
no encapsulation dot1q
no spoof-detect enable
no private-vlan
exit
interface GigabitEthernet 1/19
no encapsulation dot1q
no spoof-detect enable
no private-vlan
exit
interface GigabitEthernet 1/20
no encapsulation dot1q
no spoof-detect enable
no private-vlan
exit
interface GigabitEthernet 1/21
no encapsulation dot1q
no spoof-detect enable
no private-vlan
exit
interface GigabitEthernet 1/22
no encapsulation dot1q
no spoof-detect enable
no private-vlan
exit
interface GigabitEthernet 1/23
no encapsulation dot1q
no spoof-detect enable
no private-vlan
exit
interface GigabitEthernet 1/24
no encapsulation dot1q
no spoof-detect enable
no private-vlan
exit
interface GigabitEthernet 1/25
no encapsulation dot1q
no spoof-detect enable
no private-vlan
exit
interface GigabitEthernet 1/26
no encapsulation dot1q
no spoof-detect enable
no private-vlan
exit

#
# ISIS SPBM CONFIGURATION
#

router isis
spbm 1
spbm 1 nick-name 0.00.22
spbm 1 b-vid 4051-4052 primary 4051
no spbm 1 routed-multicast-ttl1-bridging enable
no spbm 1 stp-multi-homing enable
exit
no spbm nick-name server

#
# ISIS SPBM IPVPN CONFIGURATION
#

#
# SPB-PIM-GW CONFIGURATION
#

router isis
no spbm 1 multicast spb-pim-gw gateway enable
no spbm 1 multicast spb-pim-gw controller enable
exit

#
# GLOBAL AUTO-SENSE CONFIGURATION - PHASE I
#

default auto-sense dhcp-detection
default auto-sense wait-interval
auto-sense auto-mlt enable
auto-sense isis hello-auth type none

#
# MLT CONFIGURATION
#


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

no rmon
rmon util-method half

#
# VLAN CONFIGURATION
#

vlan members remove 1 1/1-1/26 portmember
interface Vlan 1
no migrate-to-mgmt
no ip directed-broadcast
no ip bfd
no nlb-mode
no mvpn-isid
no ip spb-multicast enable
no ip spb-pim-gw enable
no vlan rmon 1
interface vlan 1
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 
no ip igmp proxy
no ip igmp router-alert
no ip igmp snooping
no ip igmp upnp-filter
no ip igmp routed-spb-querier-addr
no ip igmp snoop-querier-addr
no ip igmp snoop-querier
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
ip igmp version 2
no ip igmp ssm-snoop
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp stream-limit 
no ip dhcp-relay 
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld version 1
no ipv6 mld snooping
ipv6 mld dynamic-downgrade-version
no ipv6 mld ssm-snoop 

no ipv6 fhs snooping dhcp enable
no ipv6 fhs nd-inspection enable
no ip dhcp-snooping enable
no ip arp-inspection enable
no ip igmp mrdisc 
ip igmp mrdisc maxadvertinterval 20 minadvertinterval 15 maxinitadvertisements 3 maxinitadvertinterval 2 neighdeadinterval 60
exit
vlan create 4048 name "onboarding-vlan" type pvlan-mstprstp 0 secondary 4049
vlan i-sid 4048 15999999
interface Vlan 4048
no migrate-to-mgmt
no ip directed-broadcast
no ip bfd
no nlb-mode
no mvpn-isid
no ip spb-multicast enable
no ip spb-pim-gw enable
no vlan rmon 4048
interface vlan 4048
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 
no ip igmp proxy
no ip igmp router-alert
no ip igmp snooping
no ip igmp upnp-filter
no ip igmp routed-spb-querier-addr
no ip igmp snoop-querier-addr
no ip igmp snoop-querier
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
ip igmp version 2
no ip igmp ssm-snoop
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp stream-limit 
no ip dhcp-relay 
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld version 1
no ipv6 mld snooping
ipv6 mld dynamic-downgrade-version
no ipv6 mld ssm-snoop 

no ipv6 fhs snooping dhcp enable
no ipv6 fhs nd-inspection enable
no ip dhcp-snooping enable
no ip arp-inspection enable
no ip igmp mrdisc 
ip igmp mrdisc maxadvertinterval 20 minadvertinterval 15 maxinitadvertisements 3 maxinitadvertinterval 2 neighdeadinterval 60
exit

#
# MSTP CONFIGURATION
#

spanning-tree mstp forward-time 1500 max-age 2000 max-hop 2000 pathcost-type bits32 priority 32768 tx-holdcount 6 version mstp
spanning-tree mstp region config-id-sel 0 region-name 0c:22:ce:9d:00:00 region-version 0
spanning-tree tc-receive-alarm-threshold interval 1
spanning-tree tc-receive-alarm-threshold count 2

#
# DVR CONFIGURATION
#


#
# NLS CONFIGURATION
#

mgmt oob
enable
no ip icmp drop-fragments
no ipv6 icmp drop-fragments
no force-topology-ip
no rmon
exit
mgmt vlan 4048
mac-offset 0
enable
no ip icmp drop-fragments
no ipv6 icmp drop-fragments
no force-topology-ip
no rmon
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

no ipv6 fhs enable
no ipv6 fhs dhcp-guard enable
no ipv6 fhs ra-guard enable
no ipv6 fhs nd-inspection enable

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

no sflow enable
default sflow collector 1 port
default sflow collector 1 timeout
default sflow collector 2 port
default sflow collector 2 timeout

#
# DHCP SNOOPING CONFIGURATION
#

no ip dhcp-snooping enable

#
# VIRTUAL IST CONFIGURATION
#


#
# MLT INTERFACE CONFIGURATION
#


#
# PORT CONFIGURATION - PHASE II
#

interface mgmtEthernet mgmt
auto-negotiate
no shutdown
exit
interface GigabitEthernet 1/1
no ip mroute stream-limit
no untagged-frames-discard
default-vlan-id 0
no untag-port-default-vlan enable
no high-secure
auto-negotiate
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
isis
isis l1-hello-interval 9
isis l1-hello-multiplier 3
isis spbm 1
isis spbm 1 l1-metric 10
isis spbm 1 interface-type pt-pt
isis enable
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1216
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 20000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/1 enable
no energy-saver eee enable
exit
interface gigabitethernet 1/1
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit
interface GigabitEthernet 1/2
no ip mroute stream-limit
no tagged-frames-discard enable
no high-secure
auto-negotiate
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1217
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 20000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/2 enable
no energy-saver eee enable
exit
interface gigabitethernet 1/2
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit
interface GigabitEthernet 1/3
no ip mroute stream-limit
no tagged-frames-discard enable
no high-secure
auto-negotiate
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1218
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 20000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/3 enable
no energy-saver eee enable
exit
interface gigabitethernet 1/3
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit
interface GigabitEthernet 1/4
no ip mroute stream-limit
no tagged-frames-discard enable
no high-secure
auto-negotiate
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1219
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 20000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/4 enable
no energy-saver eee enable
exit
interface gigabitethernet 1/4
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit
interface GigabitEthernet 1/5
no ip mroute stream-limit
no tagged-frames-discard enable
no high-secure
auto-negotiate
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1220
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 200000000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/5 enable
no energy-saver eee enable
exit
interface gigabitethernet 1/5
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit
interface GigabitEthernet 1/6
no ip mroute stream-limit
no tagged-frames-discard enable
no high-secure
auto-negotiate
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1221
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 200000000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/6 enable
no energy-saver eee enable
exit
interface gigabitethernet 1/6
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit
interface GigabitEthernet 1/7
no ip mroute stream-limit
no tagged-frames-discard enable
no high-secure
auto-negotiate
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1222
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 200000000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/7 enable
no energy-saver eee enable
exit
interface gigabitethernet 1/7
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit
interface GigabitEthernet 1/8
no ip mroute stream-limit
no tagged-frames-discard enable
no high-secure
auto-negotiate
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1223
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 200000000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/8 enable
no energy-saver eee enable
exit
interface gigabitethernet 1/8
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit
interface GigabitEthernet 1/9
no ip mroute stream-limit
no tagged-frames-discard enable
no high-secure
auto-negotiate
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1224
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 200000000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/9 enable
no energy-saver eee enable
exit
interface gigabitethernet 1/9
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit
interface GigabitEthernet 1/10
no ip mroute stream-limit
no tagged-frames-discard enable
no high-secure
auto-negotiate
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1225
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 200000000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/10 enable
no energy-saver eee enable
exit
interface gigabitethernet 1/10
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit
interface GigabitEthernet 1/11
no ip mroute stream-limit
no tagged-frames-discard enable
no high-secure
auto-negotiate
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1226
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 200000000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/11 enable
no energy-saver eee enable
exit
interface gigabitethernet 1/11
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit
interface GigabitEthernet 1/12
no ip mroute stream-limit
no tagged-frames-discard enable
no high-secure
auto-negotiate
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1227
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 200000000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/12 enable
no energy-saver eee enable
exit
interface gigabitethernet 1/12
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit
interface GigabitEthernet 1/13
no ip mroute stream-limit
no tagged-frames-discard enable
no high-secure
auto-negotiate
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1228
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 200000000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/13 enable
no energy-saver eee enable
exit
interface gigabitethernet 1/13
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit
interface GigabitEthernet 1/14
no ip mroute stream-limit
no tagged-frames-discard enable
no high-secure
auto-negotiate
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1229
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 200000000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/14 enable
no energy-saver eee enable
exit
interface gigabitethernet 1/14
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit
interface GigabitEthernet 1/15
no ip mroute stream-limit
no tagged-frames-discard enable
no high-secure
auto-negotiate
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1230
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 200000000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/15 enable
no energy-saver eee enable
exit
interface gigabitethernet 1/15
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit
interface GigabitEthernet 1/16
no ip mroute stream-limit
no tagged-frames-discard enable
no high-secure
auto-negotiate
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1231
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 200000000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/16 enable
no energy-saver eee enable
exit
interface gigabitethernet 1/16
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit
interface GigabitEthernet 1/17
no ip mroute stream-limit
no tagged-frames-discard enable
no high-secure
auto-negotiate
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1232
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 200000000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/17 enable
no energy-saver eee enable
exit
interface gigabitethernet 1/17
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit
interface GigabitEthernet 1/18
no ip mroute stream-limit
no tagged-frames-discard enable
no high-secure
auto-negotiate
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1233
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 200000000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/18 enable
no energy-saver eee enable
exit
interface gigabitethernet 1/18
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit
interface GigabitEthernet 1/19
no ip mroute stream-limit
no tagged-frames-discard enable
no high-secure
auto-negotiate
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1234
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 200000000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/19 enable
no energy-saver eee enable
exit
interface gigabitethernet 1/19
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit
interface GigabitEthernet 1/20
no ip mroute stream-limit
no tagged-frames-discard enable
no high-secure
auto-negotiate
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1235
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 200000000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/20 enable
no energy-saver eee enable
exit
interface gigabitethernet 1/20
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit
interface GigabitEthernet 1/21
no ip mroute stream-limit
no tagged-frames-discard enable
no high-secure
auto-negotiate
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1236
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 200000000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/21 enable
no energy-saver eee enable
exit
interface gigabitethernet 1/21
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit
interface GigabitEthernet 1/22
no ip mroute stream-limit
no tagged-frames-discard enable
no high-secure
auto-negotiate
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1237
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 200000000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/22 enable
no energy-saver eee enable
exit
interface gigabitethernet 1/22
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit
interface GigabitEthernet 1/23
no ip mroute stream-limit
no tagged-frames-discard enable
no high-secure
auto-negotiate
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1238
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 200000000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/23 enable
no energy-saver eee enable
exit
interface gigabitethernet 1/23
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit
interface GigabitEthernet 1/24
no ip mroute stream-limit
no tagged-frames-discard enable
no high-secure
auto-negotiate
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1239
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 200000000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/24 enable
no energy-saver eee enable
exit
interface gigabitethernet 1/24
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit
interface GigabitEthernet 1/25
no ip mroute stream-limit
no tagged-frames-discard enable
no high-secure
auto-negotiate
fec auto
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1240
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 200000000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/25 enable
exit
interface gigabitethernet 1/25
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit
interface GigabitEthernet 1/26
no ip mroute stream-limit
no tagged-frames-discard enable
no high-secure
auto-negotiate
fec auto
no rate-limit multicast 
no rate-limit broadcast 
no rate-limit unknown-unicast 
no rate-limit action shutdown 
default rate-limit action threshold 
no rate-limit action trap-interval 
no qos 802.1p-override enable 
ip mroute max-allowed-streams 1984
ip mroute max-allowed-streams-timer-check 10
no tx-flow-control
enable-diffserv enable
no access-diffserv enable
no auto-sense enable
no flex-uni enable
no auto-sense data i-sid
no auto-sense no-nni
default auto-sense wait-interval
no shutdown
no slpp packet-rx 
slpp packet-rx-threshold 1
no slpp-guard enable
slpp-guard timeout 60
no ip directed-broadcast enable
no ip spb-multicast enable
no ip spb-pim-gw enable
no nodealias enable
no ip dhcp-relay
ip irdp multicast
ip irdp address 255.255.255.255 holdtime 1800 maxadvertinterval 600 minadvertinterval 450 preference 0
lacp aggr-wait-time 2000
lacp fast-periodic-time 1000
lacp key 1244
no lacp aggregation enable
lacp mode active
lacp partner-key 0
lacp partner-port 0
lacp partner-port-priority 0
lacp partner-state 0x0
lacp partner-system-id 00:00:00:00:00:00
lacp partner-system-priority 0
lacp priority 32768
lacp slow-periodic-time 30000
lacp system-priority 32768
lacp timeout-time long
lacp timeout-scale 3
no lacp enable
vlacp fast-periodic-time 200 slow-periodic-time 30000 timeout long timeout-scale 3 ethertype 0x8103 funcmac-addr 01:80:c2:00:11:00
no vlacp enable
vlacp flap-frequency 3 flap-interval 60
no vlacp flap-detect enable
no spanning-tree bpduguard enable
spanning-tree bpduguard timeout 120
spanning-tree mstp cost 200000000 edge-port false force-port-state enable hello-time 200 p2p auto priority 128 protocol-migration false
no spanning-tree mstp allow-rstp-migration enable restricted-role enable restricted-tcn enable
no mac-security limit-learning enable
mac-security limit-learning max-addrs 1024
no lldp cdp enable
lldp tx-tlv local-mgmt-addr
lldp tx-tlv port-desc
lldp tx-tlv sys-name
lldp tx-tlv sys-desc
lldp tx-tlv sys-cap
lldp tx-tlv med med-capabilities
lldp tx-tlv med network-policy
lldp tx-tlv med location
lldp tx-tlv med inventory
no lldp tx-tlv dot3 mac-phy-config-status

lldp status txAndrx

eapol multihost mac-max 2
eapol multihost eap-mac-max 2
eapol multihost non-eap-mac-max 2
eapol multihost eap-oper-mode mhmv
default eapol guest-vlan
default eapol fail-open-vlan
default eapol guest-isid
default eapol fail-open-isid
no eapol radius-dynamic-server enable
eapol status authorized
no eapol multihost radius-non-eap-enable
eapol max-request 2
eapol quiet-interval 60
eapol re-authentication-period 3600
no eapol re-authentication
eapol traffic-control in-out

ipv6 source-guard  max-allowed-addr 4
no ipv6 source-guard enable
no sflow sampling-rate
default sflow max-header-size
no sflow counter-interval
no ip igmp router-alert 
ip igmp last-member-query-interval 10 query-interval 125 query-max-response 100 robust-value 2 version 2
ip igmp dynamic-downgrade-version
no ip igmp compatibility-mode
no ip igmp igmpv3-explicit-host-tracking
no ip igmp immediate-leave
no ip igmp upnp-filter
no energy-saver port 1/26 enable
exit
interface gigabitethernet 1/26
ipv6 mld last-listener-query-interval 1 query-interval 125 query-max-response-time 10 robust-value 2 
ipv6 mld dynamic-downgrade-version
ipv6 mld version 1

exit

#
# LINK-STATE TRACKING 
#

default link-state group 1
default link-state group 2
default link-state group 3
default link-state group 4
default link-state group 5
default link-state group 6
default link-state group 7
default link-state group 8
default link-state group 9
default link-state group 10
default link-state group 11
default link-state group 12
default link-state group 13
default link-state group 14
default link-state group 15
default link-state group 16
default link-state group 17
default link-state group 18
default link-state group 19
default link-state group 20
default link-state group 21
default link-state group 22
default link-state group 23
default link-state group 24
default link-state group 25
default link-state group 26
default link-state group 27
default link-state group 28
default link-state group 29
default link-state group 30
default link-state group 31
default link-state group 32
default link-state group 33
default link-state group 34
default link-state group 35
default link-state group 36
default link-state group 37
default link-state group 38
default link-state group 39
default link-state group 40
default link-state group 41
default link-state group 42
default link-state group 43
default link-state group 44
default link-state group 45
default link-state group 46
default link-state group 47
default link-state group 48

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

ip routing
ip alternative-route
no ip  more-specific-non-local-route enable
ip route preference protocol static 5
ip route preference protocol isis-internal 7
ip route preference protocol ospf-intra 20
ip route preference protocol ospf-inter 25
ip route preference protocol ebgp 45
ip route preference protocol rip 100
ip route preference protocol ospf-extern1 120
ip route preference protocol ospf-extern2 125
ip route preference protocol isis-external 130
ip route preference protocol ibgp 175
no ip icmp unreachable
no ip irdp
no ip ecmp
ip ecmp max-path 1
ip gratuitous-arp
no ip supernet
ip icmp echo-broadcast-request
no ip icmp drop-fragments
ip ttl 255
ip arp request-threshold 500
no ip source-route
ip arp timeout 360
no ip tcp adjust-mss enable
default ip tcp adjust-mss
no ip spb-multicast-policy enable

#
# IP CONFIGURATION -  VRF 
#

router vrf MgmtRouter
no ip  more-specific-non-local-route enable
no sd-wan-local-breakout
ip route preference protocol static 5
ip route preference protocol isis-internal 7
ip route preference protocol ospf-intra 20
ip route preference protocol ospf-inter 25
ip route preference protocol ebgp 45
ip route preference protocol rip 100
ip route preference protocol ospf-extern1 120
ip route preference protocol ospf-extern2 125
ip route preference protocol isis-external 130
ip route preference protocol ibgp 175
no ip icmp unreachable
no ip irdp
no ip ecmp
ip ecmp max-path 1
ip gratuitous-arp
no ip supernet
ip icmp echo-broadcast-request
no ip icmp drop-fragments
ip ttl 255
no ip source-route
ip arp timeout 360
no ip spb-multicast-policy enable
exit

#
# BFD CONFIGURATION -  GlobalRouter 
#

no router bfd
router bfd
no traps
exit

#
# BFD CONFIGURATION -  VRF 
#

no router bfd
router bfd
no traps
exit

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

no ip msdp enable



#
# CIRCUITLESS IPV6 INTERFACE CONFIGURATION - GlobalRouter 
#


#
# VRRP CONFIGURATION - GlobalRouter
#

router vrrp
ping-virtual-address enable
send-trap enable
ipv6 send-trap enable
exit

#
# VRRP CONFIGURATION - VRF
#

router vrrp
ping-virtual-address enable vrf MgmtRouter
send-trap enable vrf MgmtRouter
exit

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

default ip dhcp-server lease-time
no ip dhcp-server authoritative
no ip dhcp-server netbios-name-server
default ip dhcp-server netbios-node-type
no ip dhcp-server tftp server-ip
no ip dhcp-server tftp server-name
no ip dhcp-server tftp boot-file-name
no ip dhcp-server domain-name
no ip dhcp-server ntp-servers
no ip dhcp-server domain-name-servers
no ip dhcp-server tftp-server-list
no ip dhcp-server ha-peer
default ip dhcp-server ha-role
no ip dhcp-server enable

#
# RIP CONFIGURATION - GlobalRouter
#

no router rip enable

router rip
 timers basic holddown 120
 timers basic update 30
 timers basic timeout 180
default-metric 1 

exit

#
# RIP CONFIGURATION - VRF
#


#
# RIP VLAN CONFIGURATION
#


#
# IGMP CONFIGURATION - GlobalRouter 
#

ip igmp immediate-leave-mode multiple-user
no ip igmp generate-trap
no ip igmp generate-log
ip igmp stream-timeout 300
ip igmp ssm dynamic-learning 
ip igmp ssm group-range 232.0.0.0/255.0.0.0

#
# IGMP CONFIGURATION - VRF 
#

router vrf MgmtRouter
ip igmp immediate-leave-mode multiple-user
no ip igmp generate-trap
no ip igmp generate-log
ip igmp stream-timeout 300
ip igmp ssm dynamic-learning 
ip igmp ssm group-range 232.0.0.0/255.0.0.0
exit

#
# MROUTE CONFIGURATION
#

no ip mroute stats enable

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

no ip ipfix enable
ip ipfix nni enable
ip ipfix observation-domain 0
ip ipfix aging-interval 10s
ip ipfix port 1/1 enable
ip ipfix port 1/2 enable
ip ipfix port 1/3 enable
ip ipfix port 1/4 enable
ip ipfix port 1/5 enable
ip ipfix port 1/6 enable
ip ipfix port 1/7 enable
ip ipfix port 1/8 enable
ip ipfix port 1/9 enable
ip ipfix port 1/10 enable
ip ipfix port 1/11 enable
ip ipfix port 1/12 enable
ip ipfix port 1/13 enable
ip ipfix port 1/14 enable
ip ipfix port 1/15 enable
ip ipfix port 1/16 enable
ip ipfix port 1/17 enable
ip ipfix port 1/18 enable
ip ipfix port 1/19 enable
ip ipfix port 1/20 enable
ip ipfix port 1/21 enable
ip ipfix port 1/22 enable
ip ipfix port 1/23 enable
ip ipfix port 1/24 enable
ip ipfix port 1/25 enable
ip ipfix port 1/26 enable

#
# RSMLT CONFIGURATION
#

no ip rsmlt edge-support

#
# IPV6 CONFIGURATION - GlobalRouter 
#

ipv6 forwarding
ipv6 hop-limit 64
ipv6 icmp error-interval 1000
ipv6 icmp error-quota 50
no ipv6 icmp unreach-msg
ipv6 icmp addr-unreach
ipv6 icmp port-unreach
ipv6 icmp echo-multicast-request
no ipv6 icmp drop-fragments
ipv6 route static enable
no ipv6 source-route
ipv6 alternative-route
no ipv6 ecmp enable
ipv6 ecmp max-path 1
ipv6 route preference protocol static 5
ipv6 route preference protocol spbm-level1 7
ipv6 route preference protocol ospfv3-intra 20
ipv6 route preference protocol ospfv3-inter 25
ipv6 route preference protocol ebgp 45
ipv6 route preference protocol ripng 100
ipv6 route preference protocol ospfv3-extern1 120
ipv6 route preference protocol ospfv3-extern2 125
ipv6 route preference protocol ibgp 175

#
# MLD CONFIGURATION - GlobalRouter 
#

no ipv6 mld generate-trap
no ipv6 mld generate-log

#
# MROUTE6 CONFIGURATION
#

no ipv6 mroute stats enable

#
# ISIS CONFIGURATION
#

router isis
no backbone enable
hello-padding
is-type l1
manual-area 49.0001 
exit

#
# LOGICAL ISIS CONFIGURATION
#


#
# VLAN NODAL MEP/MIP CONFIGURATION
#


#
# QOS CONFIGURATION - PHASE II 
#

qos queue-profile 1 name "default"
qos queue-profile 1 member add 1/1-1/26
no qos queue-profile queue   1   0   min-weight
no qos queue-profile queue   1   1   min-weight
no qos queue-profile queue   1   2   min-weight
no qos queue-profile queue   1   3   min-weight
no qos queue-profile queue   1   4   min-weight
no qos queue-profile queue   1   5   min-weight
no qos queue-profile queue   1   6   min-weight
no qos queue-profile queue   1   7   min-weight
no qos queue-profile queue   1   0 rate-limit-enable
no qos queue-profile queue   1   1 rate-limit-enable
no qos queue-profile queue   1   2 rate-limit-enable
no qos queue-profile queue   1   3 rate-limit-enable
no qos queue-profile queue   1   4 rate-limit-enable
no qos queue-profile queue   1   5 rate-limit-enable
qos queue-profile queue   1   6 rate-limit-enable
qos queue-profile queue   1   7 rate-limit-enable
qos queue-profile 1 apply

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
ntp interval 8
ntp master 10
no ntp master

#
# ES CONFIGURATION
#

no energy-saver schedule
no energy-saver efficiency-mode
no energy-saver poe-power-saving
no energy-saver enable
exit
energy-saver deactivate
configure terminal

#
#  OSPF CONFIGURATION - GlobalRouter 
#

no router ospf enable
router ospf 
no as-boundary-router enable 
no auto-vlink 
no bad-lsa-ignore enable 
timers basic holddown 10 
no trap enable 
no rfc1583-compatibility enable 
no helper-mode-disable
router-id 206.157.1.0 
default-cost ethernet 100
default-cost fast-ethernet 10
default-cost gig-ethernet 1
default-cost ten-gig-ethernet 1
default-cost forty-gig-ethernet 1
default-cost vlan 10

area 0.0.0.0 import external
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

router bgp
bgp confederation  identifier 0
auto-peer-restart enable
auto-summary
ibgp-report-import-rt enable
no-med-path-is-worst enable
synchronization
bgp multiple-paths 1
bgp aggregation enable
bgp default local-preference 100
default-metric -1
no bgp always-compare-med
no bgp deterministic-med enable
ignore-illegal-rtrid enable
no default-information originate
no flap-dampening enable
global-debug mask none
no traps enable
no route-refresh
exit
router bgp 0
no router bgp enable
router bgp
debug-screen off
no quick-start enable
no default-information ipv6-originate
route-reflector enable
bgp client-to-client reflection
bgp cluster-id 0.0.0.0
exit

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

no slpp enable
slpp tx-interval 500

#
# RATE LIMIT CONFIGURATION
#

rate-limit poll-interval 3 

#
# FILTER CONFIGURATION
#


#
# APPLICATION TELEMETRY CONFIGURATION
#

no app-telemetry enable

#
# IPV6 TUNNEL CONFIGURATION
#


#
#  IPV6 OSPFV3 CONFIGURATION - GlobalRouter 
#

no router ospf ipv6-enable
router ospf
ipv6 router-id 206.157.1.0
ipv6 default-cost ethernet 100
ipv6 default-cost fast-ethernet 10
ipv6 default-cost gig-ethernet 1
ipv6 default-cost ten-gig-ethernet 1
ipv6 default-cost forty-gig-ethernet 1
ipv6 default-cost vlan 10

no ipv6 as-boundary-router enable
no ipv6 helper-mode-disable
exit

#
# IPV6 RIPng CONFIGURATION
#

no router rip ipv6-enable
router rip
ipv6 timers basic timeout 180
ipv6 timers basic update 30
ipv6 timers basic holddown 120
no ipv6 redistribute direct enable
no ipv6 redistribute static enable
no ipv6 redistribute bgp enable
no ipv6 redistribute isis enable
no ipv6 redistribute ospf enable
no ipv6 default-information enable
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


#
# DHCP SNOOPING BINDING CONFIGURATION
#

interface gigabitEthernet 1/1
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

interface gigabitEthernet 1/2
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

interface gigabitEthernet 1/3
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

interface gigabitEthernet 1/4
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

interface gigabitEthernet 1/5
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

interface gigabitEthernet 1/6
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

interface gigabitEthernet 1/7
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

interface gigabitEthernet 1/8
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

interface gigabitEthernet 1/9
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

interface gigabitEthernet 1/10
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

interface gigabitEthernet 1/11
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

interface gigabitEthernet 1/12
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

interface gigabitEthernet 1/13
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

interface gigabitEthernet 1/14
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

interface gigabitEthernet 1/15
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

interface gigabitEthernet 1/16
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

interface gigabitEthernet 1/17
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

interface gigabitEthernet 1/18
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

interface gigabitEthernet 1/19
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

interface gigabitEthernet 1/20
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

interface gigabitEthernet 1/21
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

interface gigabitEthernet 1/22
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

interface gigabitEthernet 1/23
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

interface gigabitEthernet 1/24
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

interface gigabitEthernet 1/25
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

interface gigabitEthernet 1/26
ip dhcp-snooping untrusted

ip arp-inspection untrusted

no ip source verify

exit

#
# GLOBAL AUTO-SENSE CONFIGURATION - PHASE II
#

no auto-sense voice
default auto-sense eapol voice lldp-auth
default auto-sense eapol multihost mac-max
default auto-sense eapol multihost eap-mac-max
default auto-sense eapol multihost non-eap-mac-max
default auto-sense fa message-authentication
default auto-sense fa authentication-key
no auto-sense guest-isid enable
default auto-sense link-debounce
default auto-sense isis l1-metric
default auto-sense qos 802.1p-override
default auto-sense access-diffserv enable
no auto-sense fa proxy management i-sid
no auto-sense fa proxy-ring management i-sid
no auto-sense fa proxy-no-auth i-sid
no auto-sense fa proxy-no-auth force-authentication
no auto-sense fa camera i-sid
default auto-sense fa camera eapol status
no auto-sense fa wap-type1 i-sid
default auto-sense fa wap-type1 eapol status
no auto-sense fa ovs i-sid
default auto-sense fa ovs eapol status
no auto-sense data i-sid
auto-sense onboarding i-sid 15999999
no auto-sense sd-wan multi-area remote
no auto-sense sd-wan vrf

#
# VNID CONFIGURATION
#




#
# RADIUS CONFIGURATION
#

no radius-snmp
no radius-snmp acct-enable
radius-snmp abort-session-timer 180 re-auth-timer 180 user snmp_user
no radius enable
no radius accounting enable
no radius accounting include-cli-commands
radius auth-info-attr-value 91
no radius cli-profile
radius access-priority-attribute 192
radius maxserver 10
radius accounting attribute-value 193
radius command-access-attribute 194
radius cli-cmd-count 40 
no radius secure-flag
radius cli-commands-attribute 195
radius mcast-addr-attr-value 90
radius reachability username reachme password reachme
radius reachability keep-alive-timer 180 unreachable-timer 60
radius reachability mode use-radius

#
# TACACS CONFIGURATION
#

tacacs authentication cli
no tacacs accounting cli
tacacs authorization disable
tacacs authorization level none

#
# LLDP  CONFIGURATION
#

lldp tx-interval 30
lldp tx-hold-multiplier 4


#
# EAP  CONFIGURATION
#

eapol auto-isid-offset 15980000
no eapol auto-isid-offset enable
no eapol enable
eapol multihost non-eap-pwd-fmt mac-addr 
no eapol multihost non-eap-pwd-fmt ip-addr port-number key padding

#
# MACSEC CONFIGURATION
# 

# GLOBAL MACSec CA Configured


# GLOBAL MACsec Keychain Configured


interface GigabitEthernet 1/1
macsec cipher-suite gcm-aes-128
no macsec mka profile
no macsec connectivity-association
macsec actor-priority 0x00
no macsec mka enable
no macsec encryption enable
no macsec confidentiality-offset
no macsec enable

exit
interface GigabitEthernet 1/2
macsec cipher-suite gcm-aes-128
no macsec mka profile
no macsec connectivity-association
macsec actor-priority 0x00
no macsec mka enable
no macsec encryption enable
no macsec confidentiality-offset
no macsec enable

exit
interface GigabitEthernet 1/3
macsec cipher-suite gcm-aes-128
no macsec mka profile
no macsec connectivity-association
macsec actor-priority 0x00
no macsec mka enable
no macsec encryption enable
no macsec confidentiality-offset
no macsec enable

exit
interface GigabitEthernet 1/4
macsec cipher-suite gcm-aes-128
no macsec mka profile
no macsec connectivity-association
macsec actor-priority 0x00
no macsec mka enable
no macsec encryption enable
no macsec confidentiality-offset
no macsec enable

exit
interface GigabitEthernet 1/5
macsec cipher-suite gcm-aes-128
no macsec mka profile
no macsec connectivity-association
macsec actor-priority 0x00
no macsec mka enable
no macsec encryption enable
no macsec confidentiality-offset
no macsec enable

exit
interface GigabitEthernet 1/6
macsec cipher-suite gcm-aes-128
no macsec mka profile
no macsec connectivity-association
macsec actor-priority 0x00
no macsec mka enable
no macsec encryption enable
no macsec confidentiality-offset
no macsec enable

exit
interface GigabitEthernet 1/7
macsec cipher-suite gcm-aes-128
no macsec mka profile
no macsec connectivity-association
macsec actor-priority 0x00
no macsec mka enable
no macsec encryption enable
no macsec confidentiality-offset
no macsec enable

exit
interface GigabitEthernet 1/8
macsec cipher-suite gcm-aes-128
no macsec mka profile
no macsec connectivity-association
macsec actor-priority 0x00
no macsec mka enable
no macsec encryption enable
no macsec confidentiality-offset
no macsec enable

exit
interface GigabitEthernet 1/9
macsec cipher-suite gcm-aes-128
no macsec mka profile
no macsec connectivity-association
macsec actor-priority 0x00
no macsec mka enable
no macsec encryption enable
no macsec confidentiality-offset
no macsec enable

exit
interface GigabitEthernet 1/10
macsec cipher-suite gcm-aes-128
no macsec mka profile
no macsec connectivity-association
macsec actor-priority 0x00
no macsec mka enable
no macsec encryption enable
no macsec confidentiality-offset
no macsec enable

exit
interface GigabitEthernet 1/11
macsec cipher-suite gcm-aes-128
no macsec mka profile
no macsec connectivity-association
macsec actor-priority 0x00
no macsec mka enable
no macsec encryption enable
no macsec confidentiality-offset
no macsec enable

exit
interface GigabitEthernet 1/12
macsec cipher-suite gcm-aes-128
no macsec mka profile
no macsec connectivity-association
macsec actor-priority 0x00
no macsec mka enable
no macsec encryption enable
no macsec confidentiality-offset
no macsec enable

exit
interface GigabitEthernet 1/13
macsec cipher-suite gcm-aes-128
no macsec mka profile
no macsec connectivity-association
macsec actor-priority 0x00
no macsec mka enable
no macsec encryption enable
no macsec confidentiality-offset
no macsec enable

exit
interface GigabitEthernet 1/14
macsec cipher-suite gcm-aes-128
no macsec mka profile
no macsec connectivity-association
macsec actor-priority 0x00
no macsec mka enable
no macsec encryption enable
no macsec confidentiality-offset
no macsec enable

exit
interface GigabitEthernet 1/15
macsec cipher-suite gcm-aes-128
no macsec mka profile
no macsec connectivity-association
macsec actor-priority 0x00
no macsec mka enable
no macsec encryption enable
no macsec confidentiality-offset
no macsec enable

exit
interface GigabitEthernet 1/16
macsec cipher-suite gcm-aes-128
no macsec mka profile
no macsec connectivity-association
macsec actor-priority 0x00
no macsec mka enable
no macsec encryption enable
no macsec confidentiality-offset
no macsec enable

exit
interface GigabitEthernet 1/17
macsec cipher-suite gcm-aes-128
no macsec mka profile
no macsec connectivity-association
macsec actor-priority 0x00
no macsec mka enable
no macsec encryption enable
no macsec confidentiality-offset
no macsec enable

exit
interface GigabitEthernet 1/18
macsec cipher-suite gcm-aes-128
no macsec mka profile
no macsec connectivity-association
macsec actor-priority 0x00
no macsec mka enable
no macsec encryption enable
no macsec confidentiality-offset
no macsec enable

exit
interface GigabitEthernet 1/19
macsec cipher-suite gcm-aes-128
no macsec mka profile
no macsec connectivity-association
macsec actor-priority 0x00
no macsec mka enable
no macsec encryption enable
no macsec confidentiality-offset
no macsec enable

exit
interface GigabitEthernet 1/20
macsec cipher-suite gcm-aes-128
no macsec mka profile
no macsec connectivity-association
macsec actor-priority 0x00
no macsec mka enable
no macsec encryption enable
no macsec confidentiality-offset
no macsec enable

exit
interface GigabitEthernet 1/21
macsec cipher-suite gcm-aes-128
no macsec mka profile
no macsec connectivity-association
macsec actor-priority 0x00
no macsec mka enable
no macsec encryption enable
no macsec confidentiality-offset
no macsec enable

exit
interface GigabitEthernet 1/22
macsec cipher-suite gcm-aes-128
no macsec mka profile
no macsec connectivity-association
macsec actor-priority 0x00
no macsec mka enable
no macsec encryption enable
no macsec confidentiality-offset
no macsec enable

exit
interface GigabitEthernet 1/23
macsec cipher-suite gcm-aes-128
no macsec mka profile
no macsec connectivity-association
macsec actor-priority 0x00
no macsec mka enable
no macsec encryption enable
no macsec confidentiality-offset
no macsec enable

exit
interface GigabitEthernet 1/24
macsec cipher-suite gcm-aes-128
no macsec mka profile
no macsec connectivity-association
macsec actor-priority 0x00
no macsec mka enable
no macsec encryption enable
no macsec confidentiality-offset
no macsec enable

exit

#
# FABRIC ATTACH CONFIGURATION
#

fa assignment-timeout 240
fa discovery-timeout 240
fa enable

#
# ENDPOINT TRACKING CONFIGURATION
#


#
# SPB-PIM-GW CONFIGURATION
#


#
#  APPLICATION CONFIGURATION  
#

application
restconf tcp-port 8080
no restconf tls
restconf trap-notification
no restconf enable

exit
application
iqagent server hac.extremecloudiq.com
no iqagent proxy address
no iqagent proxy username
iqagent enable

exit
application
no openapi local-mgmt enable
openapi local-mgmt tcp-port 9443
openapi local-mgmt tls enable
openapi local-mgmt minimum-tls 1.2
openapi local-mgmt ttl 86400

exit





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

no router ospf ipv6-enable

#
# IPV6 IPSEC INTERFACE CONFIGURATION
#


#
# IP IPSEC INTERFACE CONFIGURATION
#






#
# IKE CONFIGURATION
#

ike profile "DFLT_IKE_PROFILE" dh-group modp2048
ike profile "DFLT_IKE_PROFILE" encrypt-algo aesCbc
ike profile "DFLT_IKE_PROFILE" hash-algo sha256
ike profile "DFLT_IKE_PROFILE" encrypt-key-len 256
ike profile "DFLT_IKE_PROFILE" lifetime-sec 86400
ike v2-profile "DFLT_IKE_PROFILE"
ike v2-profile "DFLT_IKE_PROFILE" dh-group modp2048   
ike v2-profile "DFLT_IKE_PROFILE" encrypt-algo aesCbc 
ike v2-profile "DFLT_IKE_PROFILE" hash-algo sha256 
ike v2-profile "DFLT_IKE_PROFILE" integrity-algo hmac-sha256 
ike v2-profile "DFLT_IKE_PROFILE" encrypt-key-len 256 
ike v2-profile "DFLT_IKE_PROFILE" lifetime-sec 86400



#
#  SYSTEM CONFIGURATION Phase 2  
#


#
# ISIS MULTI-AREA CONFIGURATION
#

router isis
multi-area flags home-always-up
exit



#
# NODE ALIAS CONFIGURATION
#

nodealias enable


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



node-b:1(config)#
```

**If the adjacency still doesn't come up**, don't spend time on it: the
question here is where the MACs are learned, and that doesn't depend on how
the fabric link was built. Fresh nodes, then on each only
`interface gigabitEthernet 1/2-1/7` / `no auto-sense enable` / `exit` (1/1
keeps auto-sense and its automatic fabric, as in round 3), check `show isis
adjacencies`, and go on with step 3.

**3. The service**, on **both** nodes:

```
configure terminal
interface gigabitEthernet 1/2
default-vlan-id 0
flex-uni enable
no shutdown
exit
i-sid 30100 elan
untagged-traffic port 1/2
exit
end
```

VPCS-1: `ip 10.30.100.11/24` · VPCS-2: `ip 10.30.100.12/24` · on VPCS-1:
`ping 10.30.100.12`. Right after the ping, on **node-a**:

```
show i-sid mac-address-entry
show interfaces gigabitEthernet fdb-entry
show vlan mac-address-entry
show interfaces gigabitEthernet i-sid
```

Output (ping and node-a):

```text
docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) 
❯ nc 192.168.1.231 5009 
����������������
Welcome to Virtual PC Simulator, version 0.8.3
Dedicated to Daling.
Build time: Sep  9 2023 11:15:00
Copyright (c) 2007-2015, Paul Meng (mirnshi@gmail.com)
All rights reserved.

VPCS is free software, distributed under the terms of the "BSD" licence.
Source code and license can be found at vpcs.sf.net.
For more information, please visit wiki.freecode.com.cn.

Press '?' to get help.

Executing the startup file


PC1> ip 10.30.100.11/24
ip 10.30.100.11/24
Checking for duplicate address...
^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 11s ✘ 130 
❯ nc 192.168.1.231 5011
����������������
Welcome to Virtual PC Simulator, version 0.8.3
Dedicated to Daling.
Build time: Sep  9 2023 11:15:00
Copyright (c) 2007-2015, Paul Meng (mirnshi@gmail.com)
All rights reserved.

VPCS is free software, distributed under the terms of the "BSD" licence.
Source code and license can be found at vpcs.sf.net.
For more information, please visit wiki.freecode.com.cn.

Press '?' to get help.

Executing the startup file


PC2> ip 10.30.100.12/24
ip 10.30.100.12/24
Checking for duplicate address...
PC2 : 10.30.100.12 255.255.255.0

PC2> ^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 19s ✘ 130 
❯ nc 192.168.1.231 5009
��������PC1 : 10.30.100.11 255.255.255.0

PC1> ping 10.30.100.12
ping 10.30.100.12

host (10.30.100.12) not reachable

PC1> ^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 7s ✘ 130 
❯ nc 192.168.1.231 5000
��������

node-a:1#
show i-sid mac-address-entry
show interfaces gigabitEthernet fdb-entry
show vlan mac-address-entry
show interfaces gigabitEthernet i-sid

node-a:1#show i-sid mac-address-entry
************************************************************************************
                Command Execution Time: Sun Nov 29 14:06:47 2026 UTC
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
                Command Execution Time: Sun Nov 29 14:06:47 2026 UTC
************************************************************************************

====================================================================================================
                                    Port Fdb
====================================================================================================
VLAN            MAC                           SMLT  
ID   STATUS     ADDRESS            INTERFACE  REMOTE
-----------------------------------------------------------------------------------------------------------

c: customer vid   u: untagged-traffic

0 out of 0 entries in all fdb(s) displayed.

node-a:1#show vlan mac-address-entry
************************************************************************************
                Command Execution Time: Sun Nov 29 14:06:47 2026 UTC
************************************************************************************

=======================================================================================================
                                               Vlan Fdb
=======================================================================================================
VLAN            MAC                                   SMLT                       
ID   STATUS     ADDRESS            INTERFACE          REMOTE   TUNNEL            
-------------------------------------------------------------------------------------------------------

c: customer vid   u: untagged-traffic

0 out of 0 entries in all fdb(s) displayed.

Total peer MAC move count : 0

node-a:1#show interfaces gigabitEthernet i-sid
************************************************************************************
                Command Execution Time: Sun Nov 29 14:06:47 2026 UTC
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
node-a:1#
```

### R4-2. An LACP MLT that comes up
Unblocks: whether a generated LACP MLT gets its members (the last two
`[UNVERIFIED]` lines).

Same nodes, after R4-1 (auto-sense is already off everywhere).

node-a, the MLT the way the generator writes it:

```
configure terminal
mlt 403 enable name "f13"
mlt 403 encapsulation dot1q
interface mlt 403
lacp enable key 403
flex-uni enable
exit
interface gigabitEthernet 1/3
encapsulation dot1q
lacp key 403 aggregation enable
lacp enable
no shutdown
exit
interface gigabitEthernet 1/4
encapsulation dot1q
lacp key 403 aggregation enable
lacp enable
no shutdown
exit
i-sid 30200 elan
c-vid 100 mlt 403
exit
lacp enable
end
```

node-b, only the LACP partner (no service, so nothing loops):

```
configure terminal
mlt 403 enable name "partner"
mlt 403 encapsulation dot1q
interface mlt 403
lacp enable key 403
exit
interface gigabitEthernet 1/3
encapsulation dot1q
lacp key 403 aggregation enable
lacp enable
no shutdown
exit
interface gigabitEthernet 1/4
encapsulation dot1q
lacp key 403 aggregation enable
lacp enable
no shutdown
exit
lacp enable
end
```

Wait about 30 seconds, then on **node-a**:

```
show mlt
show lacp interface gigabitEthernet 1/3-1/4
show running-config
```

Output (both config logs and node-a):

```text
docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) 
❯ nc 192.168.1.231 5000
��������

node-a:1#

node-a:1#

node-a:1#

node-a:1#

node-a:1#
configure terminal
mlt 403 enable name "f13"
mlt 403 encapsulation dot1q
interface mlt 403
lacp enable key 403
flex-uni enable
exit
interface gigabitEthernet 1/3
encapsulation dot1q
lacp key 403 aggregation enable
lacp enable
no shutdown
exit
interface gigabitEthernet 1/4
encapsulation dot1q
lacp key 403 aggregation enable
lacp enable
no shutdown
exit
i-sid 30200 elan
c-vid 100 mlt 403
exit
lacp enable
end
node-a:1#configure terminal
Enter configuration commands, one per line.  End with CNTL/Z.
node-a:1(config)#mlt 403 enable name "f13"
node-a:1(config)#mlt 403 encapsulation dot1q
node-a:1(config)#interface mlt 403
node-a:1(config-mlt)#lacp enable key 403
node-a:1(config-mlt)#flex-uni enable
node-a:1(config-mlt)#exit
node-a:1(config)#interface gigabitEthernet 1/3
node-a:1(config-if)#encapsulation dot1q
node-a:1(config-if)#lacp key 403 aggregation enable
node-a:1(config-if)#lacp enable
node-a:1(config-if)#no shutdown
node-a:1(config-if)#exit
node-a:1(config)#interface gigabitEthernet 1/4
node-a:1(config-if)#encapsulation dot1q
node-a:1(config-if)#lacp key 403 aggregation enable
node-a:1(config-if)#lacp enable
node-a:1(config-if)#no shutdown
node-a:1(config-if)#exit
node-a:1(config)#i-sid 30200 elan
node-a:1(elan:30200)#c-vid 100 mlt 403
node-a:1(elan:30200)#exit
node-a:1(config)#lacp enable
node-a:1(config)#
end
node-a:1#^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 10s ✘ 130 
❯ nc 192.168.1.231 5003
��������

node-b:1#
configure terminal
mlt 403 enable name "partner"
mlt 403 encapsulation dot1q
interface mlt 403
lacp enable key 403
exit
interface gigabitEthernet 1/3
encapsulation dot1q
lacp key 403 aggregation enable
lacp enable
no shutdown
exit
interface gigabitEthernet 1/4
encapsulation dot1q
lacp key 403 aggregation enable
lacp enable
no shutdown
exit
lacp enable
end
node-b:1#configure terminal
Enter configuration commands, one per line.  End with CNTL/Z.
node-b:1(config)#mlt 403 enable name "partner"
node-b:1(config)#mlt 403 encapsulation dot1q
node-b:1(config)#interface mlt 403
node-b:1(config-mlt)#lacp enable key 403
node-b:1(config-mlt)#exit
node-b:1(config)#interface gigabitEthernet 1/3
node-b:1(config-if)#encapsulation dot1q
node-b:1(config-if)#lacp key 403 aggregation enable
node-b:1(config-if)#lacp enable
node-b:1(config-if)#no shutdown
node-b:1(config-if)#exit
node-b:1(config)#interface gigabitEthernet 1/4
node-b:1(config-if)#encapsulation dot1q
node-b:1(config-if)#lacp key 403 aggregation enable
node-b:1(config-if)#lacp enable
node-b:1(config-if)#no shutdown
node-b:1(config-if)#exit
node-b:1(config)#lacp enable
node-b:1(config)#
end
node-b:1#1 2026-11-29T14:07:53.442Z node-b CP1 - 0x00064709 - 01900005 DYNAMIC CLEAR GlobalRouter MLT INFO MLT 403 is OPERATIONAL UP
1 2026-11-29T14:07:53.548Z node-b CP1 - 0x00004738 - 00000000 GlobalRouter SNMP INFO Aggregation Link State Change Trap (mltId=403, trapEvent=3: Up)


node-b:1#^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 21s ✘ 130 
❯ nc 192.168.1.231 5000
��������1 2026-11-29T14:07:52.446Z node-a CP1 - 0x00064709 - 01900005 DYNAMIC CLEAR GlobalRouter MLT INFO MLT 403 is OPERATIONAL UP
1 2026-11-29T14:07:52.470Z node-a CP1 - 0x00004738 - 00000000 GlobalRouter SNMP INFO Aggregation Link State Change Trap (mltId=403, trapEvent=3: Up)


node-a:1#
show mlt
show lacp interface gigabitEthernet 1/3-1/4
show running-config
node-a:1#show mlt
************************************************************************************
                Command Execution Time: Sun Nov 29 14:08:06 2026 UTC
************************************************************************************

==========================================================================================================================================================================
                                                                                 Mlt Info
==========================================================================================================================================================================
                                     PORT    MLT   MLT       PORT                                                  VLAN 
MLTID IFINDEX NAME                   TYPE   ADMIN CURRENT   MEMBERS                                   ORIGIN        IDS 
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------
403   6546    f13                   trunk   norm   norm     1/3-1/4                                   CONFIG       

All 1 out of 1 Total Num of mlt displayed

               DESIGNATED   LACP      LACP
MLTID IFINDEX  PORTS        ADMIN     OPER
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------
403    6546    1/3          enable      up

All 1 out of 1 Total Num of mlt displayed

                                                                                                                         WHICH PORTS
                             WHERE     LOCAL                                    REMOTE                                   PROGRAMMED

MLTID NAME                  CREATED    PORT MEMBERS                             PORT MEMBERS                             IN DATA PATH
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------
403   f13                   LOCAL      1/3-1/4                                                                           LOCAL         

All 1 out of 1 Total Num of mlt displayed

               ENCAP                          PVLAN        VID
MLTID IFINDEX  DOT1Q     LOSSLESS   PVLAN     TYPE         TYPE         FLEX-UNI
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------
403   6546     enable    disable    disable   -            -            enable   

All 1 out of 1 Total Num of mlt displayed


node-a:1#how lacp interface gigabitEthernet 1/3-1/4
          ^
% Invalid input detected at '^' marker.
node-a:1#
show running-config
Preparing to Display Configuration...
************************************************************************************
                Command Execution Time: Sun Nov 29 14:08:08 2026 UTC
************************************************************************************
#
# Sun Nov 29 14:08:08 2026 UTC
# box type             : 5520-24T-FabricEngine
# software version     : 9.4.0.0
# cli mode             : ECLI
#

#Card Info : 

#  Slot 1 : 
#       CardType          : 5520-24T-FabricEngine
#       CardDescription   : 5520-24T-FabricEngine
#       CardSerial#       : SIM5436-0000
#       CardPart#         : DSGDPM624
#       CardAssemblyDate  : 
#       CardHWRevision    : 1
#       CardHWConfig      : 
#       AdminStatus       : up
#       OperStatus        : up


--More-- (q = quit)                    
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

lacp enable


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

interface GigabitEthernet 1/1
encapsulation dot1q

exit
interface GigabitEthernet 1/2
encapsulation dot1q

exit
interface GigabitEthernet 1/3
encapsulation dot1q

exit
interface GigabitEthernet 1/4
encapsulation dot1q

exit


#                   
# ISIS SPBM CONFIGURATION
#

router isis
spbm 1
spbm 1 nick-name 0.00.21
spbm 1 b-vid 4051-4052 primary 4051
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

mlt 403 enable name "f13"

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

interface mlt 403
lacp enable key 403
flex-uni enable
exit

#
# PORT CONFIGURATION - PHASE II
#

interface GigabitEthernet 1/1
default-vlan-id 0
no shutdown
isis
isis spbm 1

isis enable         
exit
interface GigabitEthernet 1/2
default-vlan-id 0
flex-uni enable
no shutdown
no spanning-tree mstp force-port-state enable
exit
interface GigabitEthernet 1/3
default-vlan-id 0
no shutdown
lacp key 403 aggregation enable
lacp enable
no spanning-tree mstp force-port-state enable
exit
interface GigabitEthernet 1/4
default-vlan-id 0
no shutdown
lacp key 403 aggregation enable
lacp enable
no spanning-tree mstp force-port-state enable
exit
interface GigabitEthernet 1/5

no shutdown         
exit
interface GigabitEthernet 1/6
no shutdown
exit
interface GigabitEthernet 1/7
no shutdown
exit
interface GigabitEthernet 1/8
no shutdown
exit
interface GigabitEthernet 1/9
no shutdown
exit
interface GigabitEthernet 1/10
no shutdown
exit
interface GigabitEthernet 1/11
no shutdown
exit
interface GigabitEthernet 1/12
no shutdown
exit

interface GigabitEthernet 1/13
no shutdown
exit
interface GigabitEthernet 1/14
no shutdown
exit
interface GigabitEthernet 1/15
no shutdown
exit
interface GigabitEthernet 1/16
no shutdown
exit
interface GigabitEthernet 1/17
no shutdown
exit
interface GigabitEthernet 1/18
no shutdown
exit
interface GigabitEthernet 1/19
no shutdown
exit
interface GigabitEthernet 1/20
no shutdown

exit                
interface GigabitEthernet 1/21
no shutdown
exit
interface GigabitEthernet 1/22
no shutdown
exit
interface GigabitEthernet 1/23
no shutdown
exit
interface GigabitEthernet 1/24
no shutdown
exit
interface GigabitEthernet 1/25
no shutdown
exit
interface GigabitEthernet 1/26
no shutdown
exit

#
# LINK-STATE TRACKING 
#

                    

--More-- (q = quit)                 
 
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
manual-area 49.0001 
exit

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

--More-- (q = quit)                               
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

i-sid 30100 elan

untagged-traffic port 1/2
exit
i-sid 30200 elan
c-vid 100 mlt 403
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



node-a:1#                 
node-a:1#1 2026-11-29T14:08:23.378Z node-a CP1 - 0x000145f2 - 00000000 GlobalRouter BRIDGE WARNING Spanning Tree: Port 1/1 - Received 2 TCs in 1 minute(s)
show lacp inter
show lacp inter
************************************************************************************
                Command Execution Time: Sun Nov 29 14:08:27 2026 UTC
************************************************************************************

====================================================================================================
                                  Actor Admin
====================================================================================================
INDEX    SYS   SYS               KEY   PORT    PORT  STATE
         PRIO  ID                              PRIO  
-----------------------------------------------------------------------------------------------------------
1/1      32768 0c:03:54:36:00:00 1216  0xc0    32768 act long indi                     
1/2      32768 0c:03:54:36:00:00 1217  0xc1    32768 act long indi                     
1/3      32768 0c:03:54:36:00:00 403   0xc2    32768 act long aggr                     
1/4      32768 0c:03:54:36:00:00 403   0xc3    32768 act long aggr                     
1/5      32768 0c:03:54:36:00:00 1220  0xc4    32768 act long indi                     
1/6      32768 0c:03:54:36:00:00 1221  0xc5    32768 act long indi                     
1/7      32768 0c:03:54:36:00:00 1222  0xc6    32768 act long indi                     
1/8      32768 0c:03:54:36:00:00 1223  0xc7    32768 act long indi                     
1/9      32768 0c:03:54:36:00:00 1224  0xc8    32768 act long indi                     
1/10     32768 0c:03:54:36:00:00 1225  0xc9    32768 act long indi                     
1/11     32768 0c:03:54:36:00:00 1226  0xca    32768 act long indi                     
1/12     32768 0c:03:54:36:00:00 1227  0xcb    32768 act long indi                     
1/13     32768 0c:03:54:36:00:00 1228  0xcc    32768 act long indi                     

--More-- (q = quit) q
node-a:1#
node-a:1#

node-a:1#

node-a:1#show lacp inter gi 1/3-1/4
show lacp inter gi 1/3-1/4
************************************************************************************
                Command Execution Time: Sun Nov 29 14:08:35 2026 UTC
************************************************************************************

====================================================================================================
                                  Actor Admin
====================================================================================================
INDEX SYS   SYS               KEY   PORT    PORT  STATE
      PRIO  ID                              PRIO  
-----------------------------------------------------------------------------------------------------------
1/3      32768 0c:03:54:36:00:00 403   0xc2    32768 act long aggr                     
1/4      32768 0c:03:54:36:00:00 403   0xc3    32768 act long aggr                     

====================================================================================================
                                   Actor Oper
====================================================================================================
INDEX KEY   SELECTED ATTACHED AGGR  STATE
            AGGR ID  AGGR ID        
-----------------------------------------------------------------------------------------------------------
1/3      403   6546     6546     true  act long aggr sync  col  dis                   
1/4      403   6546     6546     true  act long aggr sync  col  dis                   

====================================================================================================

--More-- (q = quit)         
                                 Partner Admin
====================================================================================================
INDEX SYS   SYS               KEY   PORT    PORT  STATE
      PRIO  ID                              PRIO  
-----------------------------------------------------------------------------------------------------------
1/3      0     00:00:00:00:00:00 0     0x0     0     pas long indi                     
1/4      0     00:00:00:00:00:00 0     0x0     0     pas long indi                     

====================================================================================================
                              Partner Operational
====================================================================================================
INDEX SYS   SYS               KEY   PORT    PORT  STATE
      PRIO  ID                              PRIO  
-----------------------------------------------------------------------------------------------------------
1/3      32768 0c:22:ce:9d:00:00 403   0xc2    32768 act long aggr sync  col  dis                   
1/4      32768 0c:22:ce:9d:00:00 403   0xc3    32768 act long aggr sync  col  dis                   

====================================================================================================
                                 LACP Extention
====================================================================================================
INDEX ADMIN   OPER    FAST   SLOW   AGGRWAIT TIMEOUT FAST   SLOW   AGGRWAIT TIMEOUT
      ENABLED ENABLED TIME   TIME   TIME     SCALE   TIME   TIME   TIME    SCALE  
                      ADMIN  ADMIN  ADMIN    ADMIN   OPER   OPER   OPER     OPER   

-----------------------------------------------------------------------------------------------------------
1/3      true    true    1000   30000  2000     3       1000   30000  2000     3      
1/4      true    true    1000   30000  2000     3       1000   30000  2000     3      

node-a:1#      
node-a:1# 
```

### R4-3. Does a trunk send its default VLAN tagged?
Unblocks: the VOSS default-VLAN reading (D20). The tool now reads the default
VLAN of an `encapsulation dot1q` port as tagged (BOTH), unless
`untag-port-default-vlan enable` is set. If that is wrong, a VOSS->FE move puts
that VLAN on `c-vid` where it belongs on `untagged-traffic`, or the reverse.

Needs no fabric and nothing from R4-1/R4-2: it works on fresh nodes too. Plain
VLAN 50, two VPCS, one trunk between the nodes:

```
node-a 1/5  <--->  node-b 1/5      (trunk)
node-a 1/6  <--->  VPCS-3
node-b 1/6  <--->  VPCS-4
```

The test: node-a's trunk has **default VLAN 50**, node-b's trunk has default
VLAN 1 and VLAN 50 **tagged**. If node-a sends VLAN 50 tagged, node-b puts it
in VLAN 50 and the ping works. If node-a sends it untagged, node-b puts it in
VLAN 1 and the ping fails.

**1.** node-a:

```
enable
configure terminal
interface gigabitEthernet 1/5-1/6
no auto-sense enable
exit
vlan create 50 name "test-50" type port-mstprstp 0
interface gigabitEthernet 1/5
encapsulation dot1q
exit
vlan members remove 1 1/6
vlan members add 50 1/5-1/6
interface gigabitEthernet 1/5
default-vlan-id 50
no shutdown
exit
interface gigabitEthernet 1/6
default-vlan-id 50
no shutdown
exit
end
```

node-b, the same **without** `default-vlan-id 50` on 1/5:

```
enable
configure terminal
interface gigabitEthernet 1/5-1/6
no auto-sense enable
exit
vlan create 50 name "test-50" type port-mstprstp 0
interface gigabitEthernet 1/5
encapsulation dot1q
exit
vlan members remove 1 1/6
vlan members add 50 1/5-1/6
interface gigabitEthernet 1/5
no shutdown
exit
interface gigabitEthernet 1/6
default-vlan-id 50
no shutdown
exit
end
```

VPCS-3: `ip 10.50.0.13/24` · VPCS-4: `ip 10.50.0.14/24` · on VPCS-3:
`ping 10.50.0.14`. Then on **node-a** and **node-b**:

```
show interfaces gigabitEthernet vlan 1/5-1/6
show vlan members 50
```

**2.** Turn on untagging of the default VLAN on node-a's trunk:

```
configure terminal
interface gigabitEthernet 1/5
untag-port-default-vlan enable
exit
end
```

On VPCS-3: `ping 10.50.0.14` again (expected now: fails). Then on **node-a**:

```
show interfaces gigabitEthernet vlan 1/5
show running-config
```

Output (both config logs, both pings, the shows):

```text
docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) 
❯ nc 192.168.1.231 5000
��������

node-a:1#

node-a:1#

node-a:1#
enable
configure terminal
interface gigabitEthernet 1/5-1/6
no auto-sense enable
exit
vlan create 50 name "test-50" type port-mstprstp 0
interface gigabitEthernet 1/5
encapsulation dot1q
exit
vlan members remove 1 1/6
vlan members add 50 1/5-1/6
interface gigabitEthernet 1/5
default-vlan-id 50
no shutdown
exit
interface gigabitEthernet 1/6
default-vlan-id 50
no shutdown
exit
end
node-a:1#enable
node-a:1#configure terminal
Enter configuration commands, one per line.  End with CNTL/Z.
node-a:1(config)#interface gigabitEthernet 1/5-1/6
node-a:1(config-if)#no auto-sense enable
node-a:1(config-if)#exit
node-a:1(config)#vlan create 50 name "test-50" type port-mstprstp 0
node-a:1(config)#interface gigabitEthernet 1/5
node-a:1(config-if)#encapsulation dot1q
node-a:1(config-if)#exit
node-a:1(config)#vlan members remove 1 1/6
node-a:1(config)#vlan members add 50 1/5-1/6
node-a:1(config)#interface gigabitEthernet 1/5
node-a:1(config-if)#default-vlan-id 50
node-a:1(config-if)#no shutdown
node-a:1(config-if)#exit
node-a:1(config)#interface gigabitEthernet 1/6
node-a:1(config-if)#default-vlan-id 50
node-a:1(config-if)#no shutdown
node-a:1(config-if)#exit
node-a:1(config)#
end
node-a:1#^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 10s ✘ 130 
❯ nc 192.168.1.231 5003
��������1 2026-11-29T14:09:38.069Z node-b CP1 - 0x0000c5ec - 00300001.196 DYNAMIC CLEAR GlobalRouter HW INFO Link Up(1/5)
1 2026-11-29T14:09:44.049Z node-b CP1 - 0x0000c5ec - 00300001.197 DYNAMIC CLEAR GlobalRouter HW INFO Link Up(1/6)
1 2026-11-29T14:10:06.406Z node-b CP1 - 0x002d0609 - 00000000 GlobalRouter LLDP INFO New LLDP Neighbor Discovered on interface 1/5
1 2026-11-29T14:10:06.601Z node-b CP1 - 0x000145f2 - 00000000 GlobalRouter BRIDGE WARNING Spanning Tree: Port 1/5 - Received 2 TCs in 1 minute(s)
1 2026-11-29T14:10:07.605Z node-b CP1 - 0x000145f2 - 00000000 GlobalRouter BRIDGE WARNING Spanning Tree: Port 1/1 - Received 2 TCs in 1 minute(s)


node-b:1#

node-b:1#

node-b:1#

node-b:1#
enable
configure terminal
interface gigabitEthernet 1/5-1/6
no auto-sense enable
exit
vlan create 50 name "test-50" type port-mstprstp 0
interface gigabitEthernet 1/5
encapsulation dot1q
exit
vlan members remove 1 1/6
vlan members add 50 1/5-1/6
interface gigabitEthernet 1/5
no shutdown
exit
interface gigabitEthernet 1/6
default-vlan-id 50
no shutdown
exit
end
node-b:1#enable
node-b:1#configure terminal
Enter configuration commands, one per line.  End with CNTL/Z.
node-b:1(config)#interface gigabitEthernet 1/5-1/6
node-b:1(config-if)#no auto-sense enable
node-b:1(config-if)#exit
node-b:1(config)#vlan create 50 name "test-50" type port-mstprstp 0
node-b:1(config)#interface gigabitEthernet 1/5
node-b:1(config-if)#encapsulation dot1q
node-b:1(config-if)#exit
node-b:1(config)#vlan members remove 1 1/6
node-b:1(config)#vlan members add 50 1/5-1/6
node-b:1(config)#interface gigabitEthernet 1/5
node-b:1(config-if)#no shutdown
node-b:1(config-if)#exit
node-b:1(config)#interface gigabitEthernet 1/6
node-b:1(config-if)#default-vlan-id 50
node-b:1(config-if)#no shutdown
node-b:1(config-if)#exit
node-b:1(config)#
end
node-b:1#^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 17s ✘ 130 
❯ nc 192.168.1.231 5013
����������������
Welcome to Virtual PC Simulator, version 0.8.3
Dedicated to Daling.
Build time: Sep  9 2023 11:15:00
Copyright (c) 2007-2015, Paul Meng (mirnshi@gmail.com)
All rights reserved.

VPCS is free software, distributed under the terms of the "BSD" licence.
Source code and license can be found at vpcs.sf.net.
For more information, please visit wiki.freecode.com.cn.

Press '?' to get help.

Executing the startup file


PC3> ip 10.50.0.13/24
ip 10.50.0.13/24
Checking for duplicate address...
^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 9s ✘ 130 
❯ nc 192.168.1.231 5015
����������������
Welcome to Virtual PC Simulator, version 0.8.3
Dedicated to Daling.
Build time: Sep  9 2023 11:15:00
Copyright (c) 2007-2015, Paul Meng (mirnshi@gmail.com)
All rights reserved.

VPCS is free software, distributed under the terms of the "BSD" licence.
Source code and license can be found at vpcs.sf.net.
For more information, please visit wiki.freecode.com.cn.

Press '?' to get help.

Executing the startup file


PC4> ip 10.50.0.14/24
ip 10.50.0.14/24
Checking for duplicate address...
PC4 : 10.50.0.14 255.255.255.0

PC4> ^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 16s ✘ 130 
❯ nc 192.168.1.231 5000
��������1 2026-11-29T14:10:13.375Z node-a CP1 - 0x000145f2 - 00000000 GlobalRouter BRIDGE WARNING Spanning Tree: Port 1/1 - Received 2 TCs in 1 minute(s)


node-a:1#ping 10.50.0.14^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 5s ✘ 130 
❯ nc 192.168.1.231 5013
��������PC3 : 10.50.0.13 255.255.255.0

PC3> ping 10.50.0.14
ping 10.50.0.14

host (10.50.0.14) not reachable

PC3> ^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 7s ✘ 130 
❯ nc 192.168.1.231 5013
��������

PC3> ^[[A
ping 10.50.0.14

host (10.50.0.14) not reachable

PC3> ^[[A
ping 10.50.0.14

host (10.50.0.14) not reachable

PC3> ©^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 11s ✘ 130 
❯ nc 192.168.1.231 5000
��������

node-a:1#
show interfaces gigabitEthernet vlan 1/5-1/6
show vlan members 50
node-a:1#show interfaces gigabitEthernet vlan 1/5-1/6
************************************************************************************
                Command Execution Time: Sun Nov 29 14:12:04 2026 UTC
************************************************************************************

====================================================================================================
                                   Port Vlans
====================================================================================================
PORT             DISCARD DISCARD   DEFAULT VLAN         PORT     UNTAG    DYNAMIC UNTAG  FA/     
NUM      TAGGING TAGFRAM UNTAGFRAM VLANID  IDS          TYPE     DEFVLAN  VLANS   VLANS  Flex UNI
-----------------------------------------------------------------------------------------------------------
1/5      enable  false   false     50      50           normal   disable  P              disable 
1/6      disable false   false     50      50           normal   disable  P       50     disable 
----------------------------------------------------------------------------------------------------
DYNAMIC VLAN Legend:
P=Protocol enabled.
node-a:1#
show vlan members 50
************************************************************************************
                Command Execution Time: Sun Nov 29 14:12:05 2026 UTC
************************************************************************************

====================================================================================================
                                   Vlan Port
====================================================================================================
VLAN PORT               ACTIVE             STATIC             NOT_ALLOW         
ID   MEMBER             MEMBER             MEMBER             MEMBER            
-----------------------------------------------------------------------------------------------------------
50   1/5-1/6            1/5-1/6                                                  


node-a:1#

node-a:1#^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 15s ✘ 130 
❯ nc 192.168.1.231 5003
��������

node-b:1#
show interfaces gigabitEthernet vlan 1/5-1/6
show vlan members 50
node-b:1#show interfaces gigabitEthernet vlan 1/5-1/6
************************************************************************************
                Command Execution Time: Sun Nov 29 14:12:15 2026 UTC
************************************************************************************

====================================================================================================
                                   Port Vlans
====================================================================================================
PORT             DISCARD DISCARD   DEFAULT VLAN         PORT     UNTAG    DYNAMIC UNTAG  FA/     
NUM      TAGGING TAGFRAM UNTAGFRAM VLANID  IDS          TYPE     DEFVLAN  VLANS   VLANS  Flex UNI
-----------------------------------------------------------------------------------------------------------
1/5      enable  false   false     50      50           normal   disable  P              disable 
1/6      disable false   false     50      50           normal   disable  P       50     disable 
----------------------------------------------------------------------------------------------------
DYNAMIC VLAN Legend:
P=Protocol enabled.
node-b:1#
show vlan members 50
************************************************************************************
                Command Execution Time: Sun Nov 29 14:12:15 2026 UTC
************************************************************************************

====================================================================================================
                                   Vlan Port
====================================================================================================
VLAN PORT               ACTIVE             STATIC             NOT_ALLOW         
ID   MEMBER             MEMBER             MEMBER             MEMBER            
-----------------------------------------------------------------------------------------------------------
50   1/5-1/6            1/5-1/6                                                  


node-b:1#

node-b:1#^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 5s ✘ 130 
❯ nc 192.168.1.231 5000
��������

node-a:1#
configure terminal
interface gigabitEthernet 1/5
untag-port-default-vlan enable
exit
end
node-a:1#configure terminal
Enter configuration commands, one per line.  End with CNTL/Z.
node-a:1(config)#interface gigabitEthernet 1/5
node-a:1(config-if)#untag-port-default-vlan enable
node-a:1(config-if)#exit
node-a:1(config)#
end
node-a:1#

node-a:1#^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 13s ✘ 130 
❯ nc 192.168.1.231 5013
��������

PC3> ping 10.50.0.14
ping 10.50.0.14

host (10.50.0.14) not reachable

PC3> ^[[A
ping 10.50.0.14

host (10.50.0.14) not reachable

PC3> ©^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 21s ✘ 130 
❯ nc 192.168.1.231 5000
��������

node-a:1#

node-a:1#

node-a:1#show interfaces gigabitEthernet vlan 1/5
show running-config

show interfaces gigabitEthernet vlan 1/5
************************************************************************************
                Command Execution Time: Sun Nov 29 14:13:19 2026 UTC
************************************************************************************

====================================================================================================
                                   Port Vlans
====================================================================================================
PORT             DISCARD DISCARD   DEFAULT VLAN         PORT     UNTAG    DYNAMIC UNTAG  FA/     
NUM      TAGGING TAGFRAM UNTAGFRAM VLANID  IDS          TYPE     DEFVLAN  VLANS   VLANS  Flex UNI
-----------------------------------------------------------------------------------------------------------
1/5      enable  false   false     50      50           normal   enable   P       50     disable 
----------------------------------------------------------------------------------------------------
DYNAMIC VLAN Legend:
P=Protocol enabled.
node-a:1#show running-config
Preparing to Display Configuration...
************************************************************************************
                Command Execution Time: Sun Nov 29 14:13:19 2026 UTC
************************************************************************************
#
# Sun Nov 29 14:13:19 2026 UTC
# box type             : 5520-24T-FabricEngine
# software version     : 9.4.0.0
# cli mode             : ECLI
#

#Card Info : 

#  Slot 1 : 
#       CardType          : 5520-24T-FabricEngine
#       CardDescription   : 5520-24T-FabricEngine
#       CardSerial#       : SIM5436-0000
#       CardPart#         : DSGDPM624
#       CardAssemblyDate  : 
#       CardHWRevision    : 1
#       CardHWConfig      : 
#       AdminStatus       : up
#       OperStatus        : up


#                   

--More-- (q = quit)                   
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

lacp enable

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

interface GigabitEthernet 1/1
encapsulation dot1q

exit
interface GigabitEthernet 1/2
encapsulation dot1q

exit
interface GigabitEthernet 1/3
encapsulation dot1q

exit
interface GigabitEthernet 1/4
encapsulation dot1q

exit
interface GigabitEthernet 1/5
encapsulation dot1q

                    
exit

#
# ISIS SPBM CONFIGURATION
#

router isis
spbm 1
spbm 1 nick-name 0.00.21
spbm 1 b-vid 4051-4052 primary 4051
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

mlt 403 enable name "f13"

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
vlan create 50 name "test-50" type port-mstprstp 0 
vlan members 50 1/5-1/6 portmember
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

interface mlt 403
lacp enable key 403
flex-uni enable
exit

#
# PORT CONFIGURATION - PHASE II
#


interface GigabitEthernet 1/1
default-vlan-id 0
no shutdown
isis
isis spbm 1
isis enable
exit
interface GigabitEthernet 1/2
default-vlan-id 0
flex-uni enable
no shutdown
no spanning-tree mstp force-port-state enable
exit
interface GigabitEthernet 1/3
default-vlan-id 0
no shutdown
lacp key 403 aggregation enable
lacp enable
no spanning-tree mstp force-port-state enable
exit
interface GigabitEthernet 1/4
default-vlan-id 0
no shutdown

lacp key 403 aggregation enable
lacp enable
no spanning-tree mstp force-port-state enable
exit
interface GigabitEthernet 1/5
default-vlan-id 50
untag-port-default-vlan enable
no shutdown
exit
interface GigabitEthernet 1/6
no shutdown
exit
interface GigabitEthernet 1/7
no shutdown
exit
interface GigabitEthernet 1/8
no shutdown
exit
interface GigabitEthernet 1/9
no shutdown
exit
interface GigabitEthernet 1/10
no shutdown

exit                
interface GigabitEthernet 1/11
no shutdown
exit
interface GigabitEthernet 1/12
no shutdown
exit
interface GigabitEthernet 1/13
no shutdown
exit
interface GigabitEthernet 1/14
no shutdown
exit
interface GigabitEthernet 1/15
no shutdown
exit
interface GigabitEthernet 1/16
no shutdown
exit
interface GigabitEthernet 1/17
no shutdown
exit
interface GigabitEthernet 1/18

no shutdown         

--More-- (q = quit)                        
exit
interface GigabitEthernet 1/19
no shutdown
exit
interface GigabitEthernet 1/20
no shutdown
exit
interface GigabitEthernet 1/21
no shutdown
exit
interface GigabitEthernet 1/22
no shutdown
exit
interface GigabitEthernet 1/23
no shutdown
exit
interface GigabitEthernet 1/24
no shutdown
exit
interface GigabitEthernet 1/25
no shutdown
exit
interface GigabitEthernet 1/26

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
manual-area 49.0001 
exit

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
#  IPV6 MGMT INTERFACE CONFIGURATION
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

-# IPV6 NEIGHBOR CONFIGURATION - VRF 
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

i-sid 30100 elan
untagged-traffic port 1/2
exit
i-sid 30200 elan
c-vid 100 mlt 403
exit

#
# DHCP SNOOPING BINDING CONFIGURATION
#


#
# GLOBAL AUTO-SENSE CONFIGURATION - PHASE II
#


no auto-sense guest-isid enable

--More-- (q = quit)           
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



node-a:1#      
node-a:1#  
```

If a command is refused, paste the error and carry on; the refusal is an
answer too. (`vlan members remove 1 1/6` may say 1/6 is not in VLAN 1; fine.)

---

## B — ERS / BOSS, from work (real gear)
