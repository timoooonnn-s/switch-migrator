# Round 5 (2026-11-29), R5-1 and R5-2 as pasted, verbatim

### R5-1. Where flex-UNI MACs are learned — **highest priority**
Unblocks: the MAC check on flex-UNI new switches (FOLLOW-UPS #1).

Same topology as R4-1. **One paste per node, the same whether the nodes are
fresh or still as you left them**: on the nodes as they are, some lines are
refused because they are already set ("already in use", "Circuit Already
Exists", "Maximum number of areas"), which is fine; a `y` that gets no
question is refused too, also fine. node-b: `prompt node-b` and nick-name
`0.00.22`.

```
enable
configure terminal
prompt node-a
interface gigabitEthernet 1/1-1/26
no auto-sense enable
exit
no router isis enable
y
spbm
spbm ethertype 0x8100
router isis
spbm 1
spbm 1 nick-name 0.00.21
spbm 1 b-vid 4051-4052 primary 4051
is-type l1
manual-area 49.0001
exit
vlan create 4051 name "bvlan-1" type spbm-bvlan
vlan create 4052 name "bvlan-2" type spbm-bvlan
interface gigabitEthernet 1/1
encapsulation dot1q
no spanning-tree mstp force-port-state enable
isis
isis spbm 1
isis enable
no shutdown
exit
router isis enable
end
```

(`no spanning-tree mstp force-port-state enable` on the fabric port is what
your lab6 builds do too.) Wait a minute, then on node-a:
`show isis adjacencies`.

**Then the service, on both nodes** (on nodes still as you left them it is
already there; paste it anyway):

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
show isis spbm i-sid all
```

Output (both pastes, the adjacencies, the ping, the shows):

```text
❯ nc 192.168.1.231 5003
��������1 2026-11-29T14:13:52.943Z node-b CP1 - 0x00088544 - 00000000 Mgmt SW INFO ZTP+ discovery started
1 2026-11-29T14:13:52.948Z node-b CP1 - 0x00088544 - 00000000 Mgmt SW INFO ZTP+ discovery failed -  No DNS server configured.



Forced log-out after 900 secs.


1 2026-11-29T14:27:16.884Z node-b CP1 - 0x0003067a - 00000000 GlobalRouter SW INFO User rwa forced log-out after cli session inactivity of 900 seconds.
1 2026-11-29T14:27:16.941Z node-b CP1 - 0x00030637 - 00000000 GlobalRouter SW INFO user rwa logged out from console port

Using security software from DigiCert. Please visit https://www.digicert.com/iot/trustcore-sdk for more information

Copyright(c) 2010-2026 Extreme Networks.
All Rights Reserved.
5520
Extreme Networks Fabric Engine Build 9.4.0.0
General Availability Released Software, For use in Virtualized Lab environment only

This product is protected by one or more US patents listed at http://www.extremenetworks.com/patents along with their foreign counterparts.

EXTREME NETWORKS Fabric Engine COMMAND LINE INTERFACE

Login: 1 2026-11-29T14:28:53.094Z node-b CP1 - 0x00088544 - 00000000 Mgmt SW INFO ZTP+ discovery started
1 2026-11-29T14:28:53.099Z node-b CP1 - 0x00088544 - 00000000 Mgmt SW INFO ZTP+ discovery failed -  No DNS server configured.
1 2026-11-29T14:48:53.240Z node-b CP1 - 0x00088544 - 00000000 Mgmt SW INFO ZTP+ discovery started
1 2026-11-29T14:48:53.243Z node-b CP1 - 0x00088544 - 00000000 Mgmt SW INFO ZTP+ discovery failed -  No DNS server configured.


Login: rwa
rrwa
Password: wa
***

node-b:1>

node-b:1>1 2026-11-29T15:12:28.762Z node-b CP1 - 0x000305ca - 00000000 GlobalRouter SW INFO user rwa connected via console port


node-b:1>

node-b:1>

node-b:1>
enable
configure terminal
prompt node-a
interface gigabitEthernet 1/1-1/26
no auto-sense enable
exit
no router isis enable
y
spbm
spbm ethertype 0x8100
router isis
spbm 1
spbm 1 nick-name 0.00.21
spbm 1 b-vid 4051-4052 primary 4051
is-type l1
manual-area 49.0001
exit
vlan create 4051 name "bvlan-1" type spbm-bvlan
vlan create 4052 name "bvlan-2" type spbm-bvlan
interface gigabitEthernet 1/1
encapsulation dot1q
no spanning-tree mstp force-port-state enable
isis
isis spbm 1
isis enable
no shutdown
exit
router isis enable
end
node-b:1>enable
node-b:1#configure terminal
Enter configuration commands, one per line.  End with CNTL/Z.
node-b:1(config)#prompt node-a
node-a:1(config)#interface gigabitEthernet 1/1-1/26
node-a:1(config-if)#no auto-sense enable
node-a:1(config-if)#exit
node-a:1(config)#no router isis enable
WARNING:Disable ISIS will cause traffic disruption
Do you want to continue (y/n) ? y
node-a:1(config)#spbm
node-a:1(config)#spbm ethertype 0x8100
node-a:1(config)#router isis
node-a:1(config-isis)#spbm 1

Error: ISIS - SPBM instance already exists.

node-a:1(config-isis)#spbm 1 nick-name 0.00.21
node-a:1(config-isis)#spbm 1 b-vid 4051-4052 primary 4051
node-a:1(config-isis)#is-type l1
node-a:1(config-isis)#manual-area 49.0001

Error: ISIS - Maximum number of areas exceeded.

node-a:1(config-isis)#exit
node-a:1(config)#vlan create 4051 name "bvlan-1" type spbm-bvlan
node-a:1(config)#vlan create 4052 name "bvlan-2" type spbm-bvlan
node-a:1(config)#interface gigabitEthernet 1/1
node-a:1(config-if)#encapsulation dot1q
node-a:1(config-if)#no spanning-tree mstp force-port-state enable

Disabling CIST would also disable all other MST instances.
Are you sure you want to continue (y/n) ? isis
node-a:1(config-if)#isis spbm 1

Error: IS-IS interface is enabled, runtime change not allowed.

node-a:1(config-if)#isis enable
node-a:1(config-if)#no shutdown
node-a:1(config-if)#exit
node-a:1(config)#router isis enable
node-a:1(config)#int gi 1/1
endint gi 1/1
                    ^
% Invalid input detected at '^' marker.
node-a:1(config)#

node-a:1(config)#int gi 1/1
int gi 1/1
node-a:1(config-if)#no spanning-tree mstp force-port ena
no spanning-tree mstp force-port ena

Disabling CIST would also disable all other MST instances.
Are you sure you want to continue (y/n) ? y
y
node-a:1(config-if)#isis     
isis

Error: ISIS - Circuit Already Exists

node-a:1(config-if)#isis spbm 1
isis spbm 1

Error: IS-IS interface is enabled, runtime change not allowed.

node-a:1(config-if)#

node-a:1(config-if)#

node-a:1(config-if)#^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 1m16s ✘ 130 
❯ nc 192.168.1.231 5003
��������1 2026-11-29T15:13:53.385Z node-a CP1 - 0x00088544 - 00000000 Mgmt SW INFO ZTP+ discovery started
1 2026-11-29T15:13:53.387Z node-a CP1 - 0x00088544 - 00000000 Mgmt SW INFO ZTP+ discovery failed -  No DNS server configured.


node-a:1(config-if)#

node-a:1(config-if)#

node-a:1(config-if)#

node-a:1(config-if)#exi
exi
node-a:1(config)#

node-a:1(config)#

node-a:1(config)#

node-a:1(config)##node b
enable
configure terminal
prompt node-b
interface gigabitEthernet 1/1-1/26
no auto-sense enable
exit
no router isis enable
y
spbm
spbm ethertype 0x8100
router isis
spbm 1
spbm 1 nick-name 0.00.22
spbm 1 b-vid 4051-4052 primary 4051
is-type l1
manual-area 49.0001
exit
vlan create 4051 name "bvlan-1" type spbm-bvlan
vlan create 4052 name "bvlan-2" type spbm-bvlan
interface gigabitEthernet 1/1
encapsulation dot1q
no spanning-tree mstp force-port-state enable
isis
isis spbm 1
isis enable
no shutdown
exit
router isis enable
end#node b
node-a:1(config)#enable
node-a:1(config)#configure terminal
Enter configuration commands, one per line.  End with CNTL/Z.
node-a:1(config)#prompt node-b

node-b:1(config)#interface gigabitEthernet 1/1-1/26
node-b:1(config-if)#no auto-sense enable
node-b:1(config-if)#exit
node-b:1(config)#no router isis enable
WARNING:Disable ISIS will cause traffic disruption
Do you want to continue (y/n) ? y
node-b:1(config)#spbm
node-b:1(config)#spbm ethertype 0x8100
node-b:1(config)#router isis
node-b:1(config-isis)#spbm 1

Error: ISIS - SPBM instance already exists.

node-b:1(config-isis)#spbm 1 nick-name 0.00.22
node-b:1(config-isis)#spbm 1 b-vid 4051-4052 primary 4051
node-b:1(config-isis)#is-type l1
1 2026-11-29T15:14:11.314Z node-b CP1 - 0x00374589 - 00000000 GlobalRouter FA INFO Fabric Attach Assignments will be rejected since ISIS is disabled.
1 2026-11-29T15:14:11.334Z node-b CP1 - 0x001dc709 - 00000000 GlobalRouter ISIS INFO ISIS has been brought down by administrator
node-b:1(config-isis)#manual-area 49.0001

Error: ISIS - Maximum number of areas exceeded.

node-b:1(config-isis)#exit
node-b:1(config)#vlan create 4051 name "bvlan-1" type spbm-bvlan

Error: The specified VLAN ID is invalid or already in use 

node-b:1(config)#vlan create 4052 name "bvlan-2" type spbm-bvlan

Error: The specified VLAN ID is invalid or already in use 

node-b:1(config)#interface gigabitEthernet 1/1
node-b:1(config-if)#encapsulation dot1q
node-b:1(config-if)#no spanning-tree mstp force-port-state enable

Disabling CIST would also disable all other MST instances.
Are you sure you want to continue (y/n) ? isis
node-b:1(config-if)#isis spbm 1

Error: IS-IS interface is enabled, runtime change not allowed.

node-b:1(config-if)#isis enable
node-b:1(config-if)#no shutdown
node-b:1(config-if)#exit
node-b:1(config)#router isis enable
node-b:1(config)#end
node-b:1#

node-b:1#

node-b:1#

node-b:1#exi
exi
1 2026-11-29T15:14:18.389Z node-b CP1 - 0x00030637 - 00000000 GlobalRouter SW INFO user rwa logged out from console port

Using security software from DigiCert. Please visit https://www.digicert.com/iot/trustcore-sdk for more information

Copyright(c) 2010-2026 Extreme Networks.
All Rights Reserved.
5520
Extreme Networks Fabric Engine Build 9.4.0.0
General Availability Released Software, For use in Virtualized Lab environment only

This product is protected by one or more US patents listed at http://www.extremenetworks.com/patents along with their foreign counterparts.

EXTREME NETWORKS Fabric Engine COMMAND LINE INTERFACE

^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 23s ✘ 130 
❯ nc 192.168.1.231 5000
��������1 2026-11-29T15:12:34.334Z node-a CP1 - 0x000145f2 - 00000000 GlobalRouter BRIDGE WARNING Spanning Tree: Port 1/5 - Received 2 TCs in 1 minute(s)
1 2026-11-29T15:14:01.161Z node-a CP1 - 0x00088544 - 00000000 Mgmt SW INFO ZTP+ discovery started
1 2026-11-29T15:14:01.164Z node-a CP1 - 0x00088544 - 00000000 Mgmt SW INFO ZTP+ discovery failed -  No DNS server configured.


Login: rwa
rrwa
Password: wa
***

node-a:1>1 2026-11-29T15:14:24.262Z node-a CP1 - 0x000305ca - 00000000 GlobalRouter SW INFO user rwa connected via console port


node-a:1>enable
configure terminal
prompt node-a
interface gigabitEthernet 1/1-1/26
no auto-sense enable
exit
no router isis enable
y
spbm
spbm ethertype 0x8100
router isis
spbm 1
spbm 1 nick-name 0.00.21
spbm 1 b-vid 4051-4052 primary 4051
is-type l1
manual-area 49.0001
exit
vlan create 4051 name "bvlan-1" type spbm-bvlan
vlan create 4052 name "bvlan-2" type spbm-bvlan
interface gigabitEthernet 1/1
encapsulation dot1q
no spanning-tree mstp force-port-state enable
y
isis
isis spbm 1
isis enable
no shutdown
exit
router isis enable
end

enable
node-a:1#configure terminal
Enter configuration commands, one per line.  End with CNTL/Z.
node-a:1(config)#prompt node-a
node-a:1(config)#interface gigabitEthernet 1/1-1/26
node-a:1(config-if)#no auto-sense enable
node-a:1(config-if)#exit
node-a:1(config)#no router isis enable
WARNING:Disable ISIS will cause traffic disruption
Do you want to continue (y/n) ? y
node-a:1(config)#spbm
node-a:1(config)#spbm ethertype 0x8100
node-a:1(config)#router isis
node-a:1(config-isis)#spbm 1

Error: ISIS - SPBM instance already exists.

node-a:1(config-isis)#spbm 1 nick-name 0.00.21
node-a:1(config-isis)#spbm 1 b-vid 4051-4052 primary 4051
node-a:1(config-isis)#is-type l1
node-a:1(config-isis)#manual-area 49.0001

Error: ISIS - Maximum number of areas exceeded.

node-a:1(config-isis)#exit
node-a:1(config)#vlan create 4051 name "bvlan-1" type spbm-bvlan
node-a:1(config)#vlan create 4052 name "bvlan-2" type spbm-bvlan
node-a:1(config)#interface gigabitEthernet 1/1
node-a:1(config-if)#encapsulation dot1q
node-a:1(config-if)#no spanning-tree mstp force-port-state enable

Disabling CIST would also disable all other MST instances.
Are you sure you want to continue (y/n) ? y
node-a:1(config-if)#isis

Error: ISIS - Circuit Already Exists

node-a:1(config-if)#isis spbm 1

Error: IS-IS interface is enabled, runtime change not allowed.

node-a:1(config-if)#isis enable
node-a:1(config-if)#no shutdown
node-a:1(config-if)#exit
node-a:1(config)#router isis enable
node-a:1(config)#end
node-a:1#
node-a:1#1 2026-11-29T15:14:39.331Z node-a CP1 - 0x00004727 - 00000000 GlobalRouter SNMP INFO SPBM detected adj UP on Port1/1 , neighbor 0c22.ce9d.0084



node-a:1#

node-a:1#
node-a:1#

node-a:1#

node-a:1#con t
con t
Enter configuration commands, one per line.  End with CNTL/Z.
node-a:1(config)#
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

node-a:1(config)#configure terminal
Enter configuration commands, one per line.  End with CNTL/Z.
node-a:1(config)#interface gigabitEthernet 1/2
node-a:1(config-if)#default-vlan-id 0
node-a:1(config-if)#flex-uni enable

Error: port 1/2, Attribute field already configured to the same value.

node-a:1(config-if)#no shutdown
node-a:1(config-if)#exit
node-a:1(config)#i-sid 30100 elan
node-a:1(elan:30100)#untagged-traffic port 1/2

Error: Endpoint already exists

node-a:1(elan:30100)#exit
node-a:1(config)#end
node-a:1#

node-a:1#exi
exi

1 2026-11-29T15:15:18.269Z node-a CP1 - 0x00030637 - 00000000 GlobalRouter SW INFO user rwa logged out from console port

Using security software from DigiCert. Please visit https://www.digicert.com/iot/trustcore-sdk for more information

Copyright(c) 2010-2026 Extreme Networks.
All Rights Reserved.
5520
Extreme Networks Fabric Engine Build 9.4.0.0
General Availability Released Software, For use in Virtualized Lab environment only

This product is protected by one or more US patents listed at http://www.extremenetworks.com/patents along with their foreign counterparts.

EXTREME NETWORKS Fabric Engine COMMAND LINE INTERFACE

^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 59s ✘ 130 
❯ nc 192.168.1.231 5003
��������Login: 1 2026-11-29T15:14:39.922Z node-b CP1 - 0x00004727 - 00000000 GlobalRouter SNMP INFO SPBM detected adj INIT on Port1/1 , neighbor 0c03.5436.0084
1 2026-11-29T15:14:40.349Z node-b CP1 - 0x00004727 - 00000000 GlobalRouter SNMP INFO SPBM detected adj UP on Port1/1 , neighbor 0c03.5436.0084


Login: rwa
rwa
Password: rwa
***

node-b:1>

node-b:1>1 2026-11-29T15:15:25.439Z node-b CP1 - 0x000305ca - 00000000 GlobalRouter SW INFO user rwa connected via console port
ena
ena
node-b:1#con t
con t
Enter configuration commands, one per line.  End with CNTL/Z.
node-b:1(config)#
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

node-b:1(config)#configure terminal
Enter configuration commands, one per line.  End with CNTL/Z.
node-b:1(config)#interface gigabitEthernet 1/2
node-b:1(config-if)#default-vlan-id 0
node-b:1(config-if)#flex-uni enable

Error: port 1/2, Attribute field already configured to the same value.

node-b:1(config-if)#no shutdown
node-b:1(config-if)#exit
node-b:1(config)#i-sid 30100 elan
node-b:1(elan:30100)#untagged-traffic port 1/2

Error: Endpoint already exists

node-b:1(elan:30100)#exit
node-b:1(config)#end
node-b:1#

node-b:1#^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 16s ✘ 130 
❯ nc 192.168.1.231 5009
��������

PC1> ip 10.30.100.11/24
ip 10.30.100.11/24
Checking for duplicate address...
^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 8s ✘ 130 
❯ nc 192.168.1.231 5011
��������

PC2> ip 10.30.100.12/24
ip 10.30.100.12/24
Checking for duplicate address...
PC2 : 10.30.100.12 255.255.255.0

PC2> ^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 15s ✘ 130 
❯ nc 192.168.1.231 5009
��������PC1 : 10.30.100.11 255.255.255.0

PC1> 

PC1> ping 10.30.100.12
ping 10.30.100.12

host (10.30.100.12) not reachable

PC1> show ip
show ip

NAME        : PC1[1]
IP/MASK     : 10.30.100.11/24
GATEWAY     : 0.0.0.0
DNS         : 
MAC         : 00:50:79:66:68:01
LPORT       : 20198
RHOST:PORT  : 127.0.0.1:20199
MTU         : 1500

PC1> ^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 20s ✘ 130 
❯ nc 192.168.1.231 5000
��������Login: rwa
rrwa
Password: wa
***

node-a:1>

1 2026-11-29T15:16:35.319Z node-a CP1 - 0x000305ca - 00000000 GlobalRouter SW INFO user rwa connected via console port
node-a:1>ena
ena
node-a:1#

node-a:1#term more dis
term more dis
node-a:1#

node-a:1#
show i-sid mac-address-entry
show interfaces gigabitEthernet fdb-entry
show vlan mac-address-entry
show isis spbm i-sid all

node-a:1#show i-sid mac-address-entry
************************************************************************************
                Command Execution Time: Sun Nov 29 15:16:49 2026 UTC
************************************************************************************

============================================================================================================================================
                                                              I-SID Fdb Table
============================================================================================================================================
I-SID     STATUS     MAC-ADDRESS        INTERFACE        TYPE       DEST-MAC           BVLAN DEST-SYSNAME       AREA-ROLE  AREA-NAME        
--------------------------------------------------------------------------------------------------------------------------------------------
15999999  learned    0c:22:ce:9d:01:00  Port-1/1         NON-LOCAL  0c:22:ce:9d:00:84  4051  node-b             HOME                        

c: customer vid   u: untagged-traffic
C: manually configured; D: discovered by FA or EPT
M: FA management; E: discovered by EAP; A: auto-sense
l: discover by local switch  r: discover by remote VIST switch

All 1 out of 1 Total Num of i-sid FDB Entries displayed
node-a:1#show interfaces gigabitEthernet fdb-entry
************************************************************************************
                Command Execution Time: Sun Nov 29 15:16:49 2026 UTC
************************************************************************************

====================================================================================================
                                    Port Fdb
====================================================================================================
VLAN            MAC                           SMLT  
ID   STATUS     ADDRESS            INTERFACE  REMOTE
-----------------------------------------------------------------------------------------------------------
4048 learned    0c:22:ce:9d:01:00  Port-1/1      false 
4051 self       02:00:22:ff:ff:ff  Port-1/1      false 
4051 self       0c:22:ce:9d:00:84  Port-1/1      false 
4052 self       02:00:22:ff:ff:ff  Port-1/1      false 
4052 self       0c:22:ce:9d:00:84  Port-1/1      false 

c: customer vid   u: untagged-traffic

5 out of 9 entries in all fdb(s) displayed.

node-a:1#show vlan mac-address-entry
************************************************************************************
                Command Execution Time: Sun Nov 29 15:16:49 2026 UTC
************************************************************************************

=======================================================================================================
                                               Vlan Fdb
=======================================================================================================
VLAN            MAC                                   SMLT                       
ID   STATUS     ADDRESS            INTERFACE          REMOTE   TUNNEL            
-------------------------------------------------------------------------------------------------------
4048 learned    0c:22:ce:9d:01:00  Port-1/1           false    node-b            
4051 self       02:00:21:ff:ff:ff  Port-cpp           false    -                 
4051 self       02:00:22:ff:ff:ff  Port-1/1           false    -                 
4051 self       09:00:2b:00:00:05  Port-cpp           false    -                 
4051 self       0c:03:54:36:00:84  Port-cpp           false    -                 
4051 self       0c:22:ce:9d:00:84  Port-1/1           false    -                 
4052 self       02:00:21:ff:ff:ff  Port-cpp           false    -                 
4052 self       02:00:22:ff:ff:ff  Port-1/1           false    -                 
4052 self       09:00:2b:00:00:05  Port-cpp           false    -                 
4052 self       0c:03:54:36:00:84  Port-cpp           false    -                 
4052 self       0c:22:ce:9d:00:84  Port-1/1           false    -                 

c: customer vid   u: untagged-traffic

11 out of 11 entries in all fdb(s) displayed.

Total peer MAC move count : 0

node-a:1#show isis spbm i-sid all
************************************************************************************
                Command Execution Time: Sun Nov 29 15:16:49 2026 UTC
************************************************************************************

==========================================================================================================================================================================
                                                                              SPBM ISID INFO
==========================================================================================================================================================================
ISID      SOURCE NAME    VLAN   SYSID                TYPE         HOST_NAME                      ISID NAME                        AREA       AREA NAME
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------
15999999  0.00.21        4051   0c03.5436.0084       config       node-a                         Onboarding I-SID                 HOME                      
30100     0.00.21        4052   0c03.5436.0084       config       node-a                         ISID-30100                       HOME                      
15999999  0.00.22        4051   0c22.ce9d.0084       discover     node-b                         Onboarding I-SID                 HOME                      
30100     0.00.22        4052   0c22.ce9d.0084       discover     node-b                         ISID-30100                       HOME                      

--------------------------------------------------------------------------------------------------------------------------------------------------------------------------
Home:   Total number of SPBM ISID entries configured: 2
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------
Home:   Total number of SPBM ISID entries discovered: 2
Remote: Total number of SPBM ISID entries discovered: 0
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------
Home:   Total number of SPBM ISID entries: 4
Remote: Total number of SPBM ISID entries: 0
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------

node-a:1#
```

### R5-2. Does a trunk send its default VLAN tagged?
Unblocks: the VOSS default-VLAN reading (D20).

Same cabling as R4-3 (node-a 1/5 — node-b 1/5, VPCS-3 on node-a 1/6, VPCS-4
on node-b 1/6). This time node-b's trunk has default VLAN **51**, so an
untagged frame from node-a lands in 51 and only a **tagged** VLAN 50 frame
reaches VPCS-4. Spanning tree is off on 1/5. Again one paste per node, fresh
or as left.

**First, before any paste**, on node-b (to see whether spanning tree blocked
1/5 last time):

```
show spanning-tree mstp port role 1/1-1/6
```

node-a:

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
vlan members add 50 1/5-1/6
interface gigabitEthernet 1/5
default-vlan-id 50
no untag-port-default-vlan enable
no spanning-tree mstp force-port-state enable
no shutdown
exit
interface gigabitEthernet 1/6
no shutdown
exit
end
show interfaces gigabitEthernet vlan 1/5-1/6
```

node-b:

```
enable
configure terminal
interface gigabitEthernet 1/5-1/6
no auto-sense enable
exit
vlan create 50 name "test-50" type port-mstprstp 0
vlan create 51 name "test-51" type port-mstprstp 0
interface gigabitEthernet 1/5
encapsulation dot1q
exit
vlan members add 50 1/5-1/6
vlan members add 51 1/5
interface gigabitEthernet 1/5
default-vlan-id 51
no spanning-tree mstp force-port-state enable
no shutdown
exit
interface gigabitEthernet 1/6
no shutdown
exit
end
show interfaces gigabitEthernet vlan 1/5-1/6
```

Both should show 1/5 TAGGING `enable`, node-a DEFAULT VLANID 50 with UNTAG
DEFVLAN `disable`, node-b DEFAULT VLANID 51.

1. VPCS-3: `ip 10.50.0.13/24` · VPCS-4: `ip 10.50.0.14/24` · on VPCS-3:
   `ping 10.50.0.14`. **Works** = node-a sends its default VLAN tagged (the
   tool is right). **Fails** = it sends it untagged.
2. node-a: `configure terminal` / `interface gigabitEthernet 1/5` /
   `untag-port-default-vlan enable` / `exit` / `end`, then the ping again.
   Expected: fails (untagged now, lands in VLAN 51).

If `no untag-port-default-vlan enable` is refused, try `no
untag-port-default-vlan` and paste both.

Output (the spanning-tree show, both pastes, both pings):

```text

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) 
❯ nc 192.168.1.231 5003
��������

node-b:1#show spanning-tree mstp port role 1/1-1/6

show spanning-tree mstp port role 1/1-1/6
**********************************************************************
**************
                Command Execution Time: Sun Nov 29 15:17:33 2026 UTC
************************************************************************************

====================================================================================================
                           CIST Port Roles and States
====================================================================================================
Port-Index  Port-Role    Port-State   PortSTPStatus  PortOperStatus
-----------------------------------------------------------------------------------------------------------
1/1         Disabled     Forwarding   Disabled       Disabled    
1/2         Disabled     Forwarding   Disabled       Disabled    
1/3         Designated   Forwarding   Enabled        Enabled     
1/4         Designated   Forwarding   Enabled        Enabled     
1/5         Root         Forwarding   Enabled        Enabled     
1/6         Designated   Forwarding   Enabled        Enabled     

node-b:1#
node-b:1#
node-b:1#^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 13s ✘ 130 
❯ nc 192.168.1.231 5000
��������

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
vlan members add 50 1/5-1/6
interface gigabitEthernet 1/5
default-vlan-id 50
no untag-port-default-vlan enable
no spanning-tree mstp force-port-state enable
no shutdown
exit
interface gigabitEthernet 1/6
no shutdown
exit
end
show interfaces gigabitEthernet vlan 1/5-1/6

node-a:1#enable
node-a:1#configure terminal
Enter configuration commands, one per line.  End with CNTL/Z.
node-a:1(config)#interface gigabitEthernet 1/5-1/6
node-a:1(config-if)#no auto-sense enable
node-a:1(config-if)#exit
node-a:1(config)#vlan create 50 name "test-50" type port-mstprstp 0

Error: The specified VLAN ID is invalid or already in use 

node-a:1(config)#interface gigabitEthernet 1/5
node-a:1(config-if)#encapsulation dot1q
node-a:1(config-if)#exit
node-a:1(config)#vlan members add 50 1/5-1/6
node-a:1(config)#interface gigabitEthernet 1/5
node-a:1(config-if)#default-vlan-id 50
node-a:1(config-if)#no untag-port-default-vlan enable
node-a:1(config-if)#no spanning-tree mstp force-port-state enable

Disabling CIST would also disable all other MST instances.
Are you sure you want to continue (y/n) ? no shutdown
node-a:1(config-if)#exit
node-a:1(config)#interface gigabitEthernet 1/6
node-a:1(config-if)#no shutdown
node-a:1(config-if)#exit
node-a:1(config)#end
node-a:1#show interfaces gigabitEthernet vlan 1/5-1/6
************************************************************************************
                Command Execution Time: Sun Nov 29 15:17:52 2026 UTC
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

node-a:1#^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 8s ✘ 130 
❯ nc 192.168.1.231 5003
��������

node-b:1#
enable
configure terminal
interface gigabitEthernet 1/5-1/6
no auto-sense enable
exit
vlan create 50 name "test-50" type port-mstprstp 0
vlan create 51 name "test-51" type port-mstprstp 0
interface gigabitEthernet 1/5
encapsulation dot1q
exit
vlan members add 50 1/5-1/6
vlan members add 51 1/5
interface gigabitEthernet 1/5
default-vlan-id 51
no spanning-tree mstp force-port-state enable
no shutdown
exit
interface gigabitEthernet 1/6
no shutdown
exit
end
show interfaces gigabitEthernet vlan 1/5-1/6

node-b:1#enable

node-b:1#configure terminal
Enter configuration commands, one per line.  End with CNTL/Z.
node-b:1(config)#interface gigabitEthernet 1/5-1/6
node-b:1(config-if)#no auto-sense enable
node-b:1(config-if)#exit
node-b:1(config)#vlan create 50 name "test-50" type port-mstprstp 0

Error: The specified VLAN ID is invalid or already in use 

node-b:1(config)#vlan create 51 name "test-51" type port-mstprstp 0
node-b:1(config)#interface gigabitEthernet 1/5
node-b:1(config-if)#encapsulation dot1q
node-b:1(config-if)#exit
node-b:1(config)#vlan members add 50 1/5-1/6
node-b:1(config)#vlan members add 51 1/5
node-b:1(config)#interface gigabitEthernet 1/5
node-b:1(config-if)#default-vlan-id 51
node-b:1(config-if)#no spanning-tree mstp force-port-state enable

Disabling CIST would also disable all other MST instances.
Are you sure you want to continue (y/n) ? no shutdown
node-b:1(config-if)#exit
node-b:1(config)#interface gigabitEthernet 1/6
node-b:1(config-if)#no shutdown
node-b:1(config-if)#exit
node-b:1(config)#end
node-b:1#show interfaces gigabitEthernet vlan 1/5-1/6
************************************************************************************
                Command Execution Time: Sun Nov 29 15:18:07 2026 UTC
************************************************************************************

====================================================================================================
                                   Port Vlans
====================================================================================================
PORT             DISCARD DISCARD   DEFAULT VLAN         PORT     UNTAG    DYNAMIC UNTAG  FA/     
NUM      TAGGING TAGFRAM UNTAGFRAM VLANID  IDS          TYPE     DEFVLAN  VLANS   VLANS  Flex UNI
-----------------------------------------------------------------------------------------------------------
1/5      enable  false   false     51      50,51        normal   disable  P              disable 
1/6      disable false   false     50      50           normal   disable  P       50     disable 
----------------------------------------------------------------------------------------------------
DYNAMIC VLAN Legend:
P=Protocol enabled.
node-b:1#
node-b:1#^[[A^[[A^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 21s ✘ 130 
❯ nc 192.168.1.231 5003
��������

node-b:1#int gi 1/6
int gi 1/6
          ^
% Invalid input detected at '^' marker.
node-b:1#con t
con t
Enter configuration commands, one per line.  End with CNTL/Z.
node-b:1(config)#int gi 1/6
int gi 1/6
node-b:1(config-if)#no spann mstp force ena
no spann mstp force ena

Disabling CIST would also disable all other MST instances.
Are you sure you want to continue (y/n) ? y
y
node-b:1(config-if)#

node-b:1(config-if)#shut 
shut 
node-b:1(config-if)#no shut1 2026-11-29T15:18:38.411Z node-b CP1 - 0x0000c5f9 - 00000000 GlobalRouter HW INFO Link Down(1/6). Port is disabled
1 2026-11-29T15:18:38.411Z node-b CP1 - 0x0000c5e7 - 00300001.197 DYNAMIC SET GlobalRouter HW INFO Link Down(1/6)

no shut
node-b:1(config-if)#

1 2026-11-29T15:18:40.362Z node-b CP1 - 0x0000c5ec - 00300001.197 DYNAMIC CLEAR GlobalRouter HW INFO Link Up(1/6)
node-b:1(config-if)#^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 19s ✘ 130 
❯ nc 192.168.1.231 5000
��������

node-a:1#ena
ena
node-a:1#con t
con t
Enter configuration commands, one per line.  End with CNTL/Z.
node-a:1(config)#int gi 1/5
int gi 1/5
node-a:1(config-if)#no spann mst force ena
no spann mst force ena

Disabling CIST would also disable all other MST instances.
Are you sure you want to continue (y/n) ? y
y
node-a:1(config-if)#shut
shut
node-a:1(config-if)#no shut1 2026-11-29T15:19:05.647Z node-a CP1 - 0x0000c5f9 - 00000000 GlobalRouter HW INFO Link Down(1/5). Port is disabled
1 2026-11-29T15:19:05.647Z node-a CP1 - 0x0000c5e7 - 00300001.196 DYNAMIC SET GlobalRouter HW INFO Link Down(1/5)

no shut
node-a:1(config-if)#

node-a:1(config-if)#1 2026-11-29T15:19:07.084Z node-a CP1 - 0x0000c5ec - 00300001.196 DYNAMIC CLEAR GlobalRouter HW INFO Link Up(1/5)
^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 34s ✘ 130 
❯ 

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) 
❯ nc 192.168.1.231 50013

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) ✘ 1 
❯ 

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) 
❯ nc 192.168.1.231 5013 
��������

PC3> ip 10.50.0.13/24
ip 10.50.0.13/24
Checking for duplicate address...
PC3 : 10.50.0.13 255.255.255.0

PC3> ^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 10s ✘ 130 
❯ nc 192.168.1.231 5015
��������

PC4> ip 10.50.0.14/24
ip 10.50.0.14/24
Checking for duplicate address...


PC4 : 10.50.0.14 255.255.255.0

PC4> 
PC4> ^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 14s ✘ 130 
❯ nc 192.168.1.231 5013
��������

PC3> show ip
show ip

NAME        : PC3[1]
IP/MASK     : 10.50.0.13/24
GATEWAY     : 0.0.0.0
DNS         : 
MAC         : 00:50:79:66:68:02
LPORT       : 20284
RHOST:PORT  : 127.0.0.1:20285
MTU         : 1500

PC3> ing 10.50.0.14
ing 10.50.0.14
Bad command: "ing 10.50.0.14". Use ? for help.

PC3> ^[[A^[[D^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 9s ✘ 130 
❯ nc 192.168.1.231 5013
��������

PC3> ping 10.50.0.14
ping 10.50.0.14

84 bytes from 10.50.0.14 icmp_seq=1 ttl=64 time=2.630 ms
84 bytes from 10.50.0.14 icmp_seq=2 ttl=64 time=2.578 ms
84 bytes from 10.50.0.14 icmp_seq=3 ttl=64 time=2.188 ms
84 bytes from 10.50.0.14 icmp_seq=4 ttl=64 time=2.304 ms
84 bytes from 10.50.0.14 icmp_seq=5 ttl=64 time=2.309 ms

PC3> ^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 13s ✘ 130 
❯ nc 192.168.1.231 5000 
��������

node-a:1(config-if)#exi
exi
node-a:1(config)#int gi 1/5
int gi 1/5
node-a:1(config-if)#unta-port-default-vlan ena
unta-port-default-vlan ena
                        ^
% Invalid input detected at '^' marker.
node-a:1(config-if)#untag-port-default-vlan enab
untag-port-default-vlan enab
node-a:1(config-if)#exi
exi
node-a:1(config)#end
end
node-a:1#^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 52s ✘ 130 
❯ nc 192.168.1.231 5013
��������

PC3> ping 10.50.0.14
ping 10.50.0.14

10.50.0.14 icmp_seq=1 timeout
10.50.0.14 icmp_seq=2 timeout
10.50.0.14 icmp_seq=3 timeout
10.50.0.14 icmp_seq=4 timeout
10.50.0.14 icmp_seq=5 timeout

PC3> ^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 20s ✘ 130 
❯ 
```

---

## B — ERS / BOSS, from work (real gear)
