# Round 4, R4-1 steps 1-2 (2026-11-29), verbatim

Failed attempt at a manual fabric on fresh nodes; see CAPTURE-REQUESTS 'Round 4'.

```text
5520-24T-FabricEngine:1>ena
ena
c5520-24T-FabricEngine:1#on t
con t
Enter configuration commands, one per line.  End with CNTL/Z.
5520-24T-FabricEngine:1(config)#
enable
configure terminal
prompt node-a
interface gigabitEthernet 1/1-1/26
no auto-sense enable
exit

5520-24T-FabricEngine:1(config)#enable
5520-24T-FabricEngine:1(config)#configure terminal
Enter configuration commands, one per line.  End with CNTL/Z.
5520-24T-FabricEngine:1(config)#prompt node-a
node-a:1(config)#interface gigabitEthernet 1/1-1/26
node-a:1(config-if)#no auto-sense enable
node-a:1(config-if)#exit
node-a:1(config)#1 2026-11-29T13:48:51.989Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/1 entered OFF state
1 2026-11-29T13:48:51.999Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/2 entered OFF state
1 2026-11-29T13:48:52.009Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/3 entered OFF state
1 2026-11-29T13:48:52.017Z node-a CP1 - 0x00064708 - 01900005 DYNAMIC SET GlobalRouter MLT WARNING MLT 512 is OPERATIONAL DOWN
1 2026-11-29T13:48:52.022Z node-a CP1 - 0x00004726 - 00000000 GlobalRouter SNMP INFO SPBM detected adj DOWN on Mlt512 , neighbor 0c22.ce9d.0084 (5520-24T-FabricEngine)
1 2026-11-29T13:48:52.056Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/4 entered OFF state
1 2026-11-29T13:48:52.057Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/5 entered OFF state
1 2026-11-29T13:48:52.060Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/6 entered OFF state
1 2026-11-29T13:48:52.060Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/7 entered OFF state
1 2026-11-29T13:48:52.061Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/8 entered OFF state
1 2026-11-29T13:48:52.062Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/9 entered OFF state
1 2026-11-29T13:48:52.065Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/10 entered OFF state
1 2026-11-29T13:48:52.067Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/11 entered OFF state
1 2026-11-29T13:48:52.069Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/12 entered OFF state
1 2026-11-29T13:48:52.070Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/13 entered OFF state
1 2026-11-29T13:48:52.071Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/14 entered OFF state
1 2026-11-29T13:48:52.073Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/15 entered OFF state
1 2026-11-29T13:48:52.074Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/16 entered OFF state
1 2026-11-29T13:48:52.075Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/17 entered OFF state
1 2026-11-29T13:48:52.077Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/18 entered OFF state
1 2026-11-29T13:48:52.079Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/19 entered OFF state
1 2026-11-29T13:48:52.081Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/20 entered OFF state
1 2026-11-29T13:48:52.081Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/21 entered OFF state
1 2026-11-29T13:48:52.082Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/22 entered OFF state
1 2026-11-29T13:48:52.082Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/23 entered OFF state
1 2026-11-29T13:48:52.082Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/24 entered OFF state
1 2026-11-29T13:48:52.083Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/25 entered OFF state
1 2026-11-29T13:48:52.083Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/26 entered OFF state


node-a:1(config)#

node-a:1(config)#

node-a:1(config)#

node-a:1(config)#

node-a:1(config)#


node-a:1(config)#

node-a:1(config)#
node-a:1(config)#

node-a:1(config)#

node-a:1(config)#


node-a:1(config)#

node-a:1(config)#

node-a:1(config)#
node-a:1(config)#

node-a:1(config)#

node-a:1(config)#


node-a:1(config)#

node-a:1(config)#
node-a:1(config)#spbm
spbm ethertype 0x8100
vlan create 4051 name "bvlan-1" type spbm-bvlan
vlan create 4052 name "bvlan-2" type spbm-bvlan
router isis
spbm 1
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

spbm
node-a:1(config)#spbm ethertype 0x8100
node-a:1(config)#vlan create 4051 name "bvlan-1" type spbm-bvlan

Error: The specified VLAN ID is invalid or already in use 

node-a:1(config)#vlan create 4052 name "bvlan-2" type spbm-bvlan

Error: The specified VLAN ID is invalid or already in use 

node-a:1(config)#router isis
node-a:1(config-isis)#spbm 1

Error: ISIS - IS-IS is enabled, runtime change not allowed.

node-a:1(config-isis)#spbm 1 nick-name 0.00.21

Error: ISIS - IS-IS is enabled, runtime change not allowed.

node-a:1(config-isis)#spbm 1 b-vid 4051-4052 primary 4051

Error: SPBM instance 1 dynamically configured. Please configure it manually before creating the b-vlan!

node-a:1(config-isis)#is-type l1

Error: ISIS - IS-IS is enabled, runtime change not allowed.

node-a:1(config-isis)#manual-area 49.0001
node-a:1(config-isis)#exit
node-a:1(config)#interface gigabitEthernet 1/1
node-a:1(config-if)#encapsulation dot1q
node-a:1(config-if)#isis
node-a:1(config-if)#isis spbm 1
node-a:1(config-if)#isis enable
node-a:1(config-if)#no shutdown
node-a:1(config-if)#exit
node-a:1(config)#
node-a:1(config)#1 2026-11-29T13:49:22.820Z node-a CP1 - 0x00004797 - 00000000 GlobalRouter SNMP WARNING ISIS Area mismatch on local interface Port1/1 . Sending trap.
1 2026-11-29T13:49:23.054Z node-a CP1 - 0x0000479a - 00000000 GlobalRouter SNMP WARNING Recover from ISIS Area mismatch on local interface Port1/1 . Sending trap.
1 2026-11-29T13:49:23.054Z node-a CP1 - 0x00004726 - 00000000 GlobalRouter SNMP INFO SPBM detected adj UP on Port1/1 , neighbor 0c22.ce9d.0084 (5520-24T-FabricEngine)
1 2026-11-29T13:49:23.076Z node-a CP1 - 0x0000472e - 00000000 GlobalRouter SNMP WARNING SPBM ISIS node 0c03.5436.0084.00 (node-a) l1-metric 666 found mismatch l1-metric on interface Port1/1  with node 0c22.ce9d.0084.00 (5520-24T-FabricEngine) l1-metric 10. Higher l1-metric will take effect for this link.
1 2026-11-29T13:49:23.524Z node-a CP1 - 0x000145e5 - 00500001 DYNAMIC SET GlobalRouter BRIDGE INFO New MSTP CIST Root 0x000000000001 for instance 0


node-a:1(config)#

node-a:1(config)#

node-a:1(config)#

node-a:1(config)#no router isis ena
no router isis ena
WARNING:Disable ISIS will cause traffic disruption
Do you want to continue (y/n) ? y
y
node-a:1(config)#1 2026-11-29T13:49:31.353Z node-a CP1 - 0x00004726 - 00000000 GlobalRouter SNMP INFO SPBM detected adj DOWN on Port1/1 , neighbor 0c22.ce9d.0084 (5520-24T-FabricEngine)


node-a:1(config)#

node-a:1(config)#

1 2026-11-29T13:49:31.356Z node-a CP1 - 0x00374589 - 00000000 GlobalRouter FA INFO Fabric Attach Assignments will be rejected since ISIS is disabled.
1 2026-11-29T13:49:31.380Z node-a CP1 - 0x001dc709 - 00000000 GlobalRouter ISIS INFO ISIS has been brought down by administrator
node-a:1(config)#

node-a:1(config)#

node-a:1(config)#


node-a:1(config)#
node-a:1(config)#
spbm
spbm ethertype 0x8100
vlan create 4051 name "bvlan-1" type spbm-bvlan
vlan create 4052 name "bvlan-2" type spbm-bvlan
router isis
spbm 1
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

node-a:1(config)#spbm
node-a:1(config)#spbm ethertype 0x8100
node-a:1(config)#vlan create 4051 name "bvlan-1" type spbm-bvlan

Error: The specified VLAN ID is invalid or already in use 

node-a:1(config)#vlan create 4052 name "bvlan-2" type spbm-bvlan

Error: The specified VLAN ID is invalid or already in use 

node-a:1(config)#router isis
node-a:1(config-isis)#spbm 1

Error: ISIS - Can not delete SPBM instance while assigned to ISIS interfaces.

node-a:1(config-isis)#spbm 1 nick-name 0.00.21
node-a:1(config-isis)#spbm 1 b-vid 4051-4052 primary 4051

Error: SPBM instance 1 dynamically configured. Please configure it manually before creating the b-vlan!

node-a:1(config-isis)#is-type l1
node-a:1(config-isis)#manual-area 49.0001

Error: ISIS - Maximum number of areas exceeded.

node-a:1(config-isis)#exit
node-a:1(config)#interface gigabitEthernet 1/1
node-a:1(config-if)#encapsulation dot1q
node-a:1(config-if)#isis

Error: ISIS - Circuit Already Exists

node-a:1(config-if)#isis spbm 1

Error: IS-IS interface is enabled, runtime change not allowed.

1 2026-11-29T13:49:41.942Z node-a CP1 - 0x003dc604 - 00000000 GlobalRouter NICKNAME_SERVER INFO Dynamic nickname client disabled
node-a:1(config-if)#isis enable
node-a:1(config-if)#no shutdown
node-a:1(config-if)#exit
node-a:1(config)#1 2026-11-29T13:49:53.995Z node-a CP1 - 0x000145e5 - 00500001 DYNAMIC SET GlobalRouter BRIDGE INFO New MSTP CIST Root 0x0c0354360000 for instance 0


node-a:1(config)#router isis ena
router isis ena
node-a:1(config)#1 2026-11-29T13:50:09.804Z node-a CP1 - 0x00004727 - 00000000 GlobalRouter SNMP INFO SPBM detected adj UP on Port1/1 , neighbor 0c22.ce9d.0084
1 2026-11-29T13:50:10.535Z node-a CP1 - 0x000145e5 - 00500001 DYNAMIC SET GlobalRouter BRIDGE INFO New MSTP CIST Root 0x000000000001 for instance 0


node-a:1(config)#

5520-24T-FabricEngine:1>
enable
configure terminal
prompt node-b
interface gigabitEthernet 1/1-1/26
no auto-sense enable
exit

5520-24T-FabricEngine:1>enable
5520-24T-FabricEngine:1#configure terminal
Enter configuration commands, one per line.  End with CNTL/Z.
5520-24T-FabricEngine:1(config)#prompt node-b
node-b:1(config)#interface gigabitEthernet 1/1-1/26
node-b:1(config-if)#no auto-sense enable
node-b:1(config-if)#exit
node-b:1(config)#

node-b:1(config)#1 2026-11-29T13:51:42.826Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/1 entered OFF state
1 2026-11-29T13:51:42.833Z node-b CP1 - 0x00004726 - 00000000 GlobalRouter SNMP INFO SPBM detected adj DOWN on Port1/1 , neighbor 0c03.5436.0084 (node-a)
1 2026-11-29T13:51:42.836Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/2 entered OFF state
1 2026-11-29T13:51:42.841Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/3 entered OFF state
1 2026-11-29T13:51:42.846Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/4 entered OFF state
1 2026-11-29T13:51:42.849Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/5 entered OFF state
1 2026-11-29T13:51:42.849Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/6 entered OFF state
1 2026-11-29T13:51:42.849Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/7 entered OFF state
1 2026-11-29T13:51:42.849Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/8 entered OFF state
1 2026-11-29T13:51:42.850Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/9 entered OFF state
1 2026-11-29T13:51:42.850Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/10 entered OFF state
1 2026-11-29T13:51:42.850Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/11 entered OFF state
1 2026-11-29T13:51:42.850Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/12 entered OFF state
1 2026-11-29T13:51:42.851Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/13 entered OFF state
1 2026-11-29T13:51:42.851Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/14 entered OFF state
1 2026-11-29T13:51:42.851Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/15 entered OFF state
1 2026-11-29T13:51:42.851Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/16 entered OFF state
1 2026-11-29T13:51:42.877Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/17 entered OFF state
1 2026-11-29T13:51:42.878Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/18 entered OFF state
1 2026-11-29T13:51:42.878Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/19 entered OFF state
1 2026-11-29T13:51:42.878Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/20 entered OFF state
1 2026-11-29T13:51:42.878Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/21 entered OFF state
1 2026-11-29T13:51:42.878Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/22 entered OFF state
1 2026-11-29T13:51:42.878Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/23 entered OFF state
1 2026-11-29T13:51:42.878Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/24 entered OFF state
1 2026-11-29T13:51:42.878Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/25 entered OFF state
1 2026-11-29T13:51:42.878Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/26 entered OFF state


node-b:1(config)#no router isis ena
no router isis ena
WARNING:Disable ISIS will cause traffic disruption
Do you want to continue (y/n) ? y
y
node-b:1(config)#

node-b:1(config)#1 2026-11-29T13:51:48.059Z node-b CP1 - 0x00374589 - 00000000 GlobalRouter FA INFO Fabric Attach Assignments will be rejected since ISIS is disabled.
1 2026-11-29T13:51:48.083Z node-b CP1 - 0x000145f2 - 00000000 GlobalRouter BRIDGE WARNING Spanning Tree: Port 1/4 - Received 2 TCs in 1 minute(s)
1 2026-11-29T13:51:48.084Z node-b CP1 - 0x000145e5 - 00500001 DYNAMIC SET GlobalRouter BRIDGE INFO New MSTP CIST Root 0x0c0354360000 for instance 0
1 2026-11-29T13:51:48.085Z node-b CP1 - 0x000145e5 - 00500001 DYNAMIC SET GlobalRouter BRIDGE INFO New MSTP CIST Root 0x000000000001 for instance 0
1 2026-11-29T13:51:48.085Z node-b CP1 - 0x000145f2 - 00000000 GlobalRouter BRIDGE WARNING Spanning Tree: Port 1/3 - Received 2 TCs in 1 minute(s)
1 2026-11-29T13:51:48.085Z node-b CP1 - 0x000145e5 - 00500001 DYNAMIC SET GlobalRouter BRIDGE INFO New MSTP CIST Root 0x0c0354360000 for instance 0
1 2026-11-29T13:51:48.089Z node-b CP1 - 0x001dc709 - 00000000 GlobalRouter ISIS INFO ISIS has been brought down by administrator
1 2026-11-29T13:51:48.114Z node-b CP1 - 0x000145e5 - 00500001 DYNAMIC SET GlobalRouter BRIDGE INFO New MSTP CIST Root 0x000000000001 for instance 0
1 2026-11-29T13:51:56.006Z node-b CP1 - 0x000145e5 - 00500001 DYNAMIC SET GlobalRouter BRIDGE INFO New MSTP CIST Root 0x0c22ce9d0000 for instance 0
1 2026-11-29T13:51:56.008Z node-b CP1 - 0x000145e5 - 00500001 DYNAMIC SET GlobalRouter BRIDGE INFO New MSTP CIST Root 0x0c0354360000 for instance 0


node-b:1(config)#

node-b:1(config)#
spbm
spbm ethertype 0x8100
vlan create 4051 name "bvlan-1" type spbm-bvlan
vlan create 4052 name "bvlan-2" type spbm-bvlan
router isis
spbm 1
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

node-b:1(config)#spbm
node-b:1(config)#spbm ethertype 0x8100
node-b:1(config)#vlan create 4051 name "bvlan-1" type spbm-bvlan

Error: The specified VLAN ID is invalid or already in use 

node-b:1(config)#vlan create 4052 name "bvlan-2" type spbm-bvlan

Error: The specified VLAN ID is invalid or already in use 

node-b:1(config)#router isis
node-b:1(config-isis)#spbm 1
node-b:1(config-isis)#spbm 1 nick-name 0.00.22
node-b:1(config-isis)#spbm 1 b-vid 4051-4052 primary 4051
node-b:1(config-isis)#is-type l1
node-b:1(config-isis)#manual-area 49.0001
node-b:1(config-isis)#exit
node-b:1(config)#interface gigabitEthernet 1/1
node-b:1(config-if)#encapsulation dot1q
node-b:1(config-if)#isis
node-b:1(config-if)#isis spbm 1
1 2026-11-29T13:52:03.826Z node-b CP1 - 0x003dc604 - 00000000 GlobalRouter NICKNAME_SERVER INFO Dynamic nickname client disabled
node-b:1(config-if)#isis enable
node-b:1(config-if)#no shutdown
node-b:1(config-if)#exit
node-b:1(config)#

node-b:1(config)#

node-b:1(config)#router isis ena
router isis ena

Error: Vlan does not exist. The SPBM Vlan must exist before assigning to a SPBM instance.

node-b:1(config)#
```
