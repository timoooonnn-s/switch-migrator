# Round 6 (2026-11-29), R6-1 as pasted, verbatim

### R6-1. One MAC on this switch's own flex-UNI port
Unblocks: the MAC check on flex-UNI new switches (FOLLOW-UPS #1) - the
only row shape still unseen.

Nodes as you left them after round 5 (fabric up, I-SID 30100 on 1/2 of both).
If the lab was reset: the R5-1 paste and service from `round5_transcript.md`
first.

On **node-a**, before anything:

```
show interfaces gigabitEthernet state 1/1-1/7
show interfaces gigabitEthernet i-sid
```

Then bounce the VPCS port on **both** nodes (in R5-2 the ping only worked
after a bounce):

```
configure terminal
interface gigabitEthernet 1/2
shutdown
no shutdown
exit
end
```

VPCS-1: `ping 10.30.100.12` (if VPCS lost its address: `ip 10.30.100.11/24`,
VPCS-2 `ip 10.30.100.12/24`). Right after, on **node-a**:

```
show i-sid mac-address-entry
show i-sid mac-address-entry 30100
show interfaces gigabitEthernet fdb-entry
```

If the ping still fails: is VPCS-1 really on node-a 1/2? The `state` show
says which ports have a link.

Output:

```text

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) 
❯ nc 192.168.1.231 5000
��������

node-a:1#term more dis
term more dis
node-a:1#
show interfaces gigabitEthernet state 1/1-1/7
show interfaces gigabitEthernet i-sid
node-a:1#show interfaces gigabitEthernet state 1/1-1/7
************************************************************************************
                Command Execution Time: Sun Nov 29 15:28:16 2026 UTC
************************************************************************************

====================================================================================================
                                   Port State
====================================================================================================
PORT NUM   ADMINSTATUS  PORTSTATE   REASON        DATE               FA/Flex UNI
-----------------------------------------------------------------------------------------------------------
1/1        up           up          --            11/29/26 14:01:44  disable    
1/2        up           up          --            11/29/26 14:01:44  enable     
1/3        up           up          --            11/29/26 14:01:44  disable    
1/4        up           up          --            11/29/26 14:01:43  disable    
1/5        up           up          --            11/29/26 15:19:07  disable    
1/6        up           up          --            11/29/26 14:09:37  disable    
1/7        up           down        --            11/29/26 14:01:38  disable    

node-a:1#
show interfaces gigabitEthernet i-sid
************************************************************************************
                Command Execution Time: Sun Nov 29 15:28:17 2026 UTC
************************************************************************************

==================================================================================================================================
                                                          PORT Isid Info
==================================================================================================================================
                ISID                   ISID                                 ISID                                        MAC     
PORTNUM IFINDEX ID       VLANID C-VID  TYPE     ORIGIN                      NAME                             BPDU       SUNI    
----------------------------------------------------------------------------------------------------------------------------------
1/2     193     30100    N/A    untag  ELAN     C  ---  -  ---  -  -  --    ISID-30100                       disabled   FALSE   
----------------------------------------------------------------------------------------------------------------------------------

1 out of 2 Total Num of i-sid endpoints displayed

ORIGIN Legend:
C: manually configured; D: discovered by FA or EPT; M: FA management; E: discovered by EAP
A: auto-sense; R: multi-area redist; RV: radius created vlan; S: static routed multicast
l: discover by local switch  r: discover by remote VIST switch
node-a:1#

node-a:1#
configure terminal
interface gigabitEthernet 1/2
shutdown
no shutdown
exit
end
node-a:1#configure terminal
Enter configuration commands, one per line.  End with CNTL/Z.
node-a:1(config)#interface gigabitEthernet 1/2
node-a:1(config-if)#shutdown
node-a:1(config-if)#no shutdown
node-a:1(config-if)#exit
node-a:1(config)#
1 2026-11-29T15:28:35.135Z node-a CP1 - 0x0000c5f9 - 00000000 GlobalRouter HW INFO Link Down(1/2). Port is disabled
1 2026-11-29T15:28:35.135Z node-a CP1 - 0x0000c5e7 - 00300001.193 DYNAMIC SET GlobalRouter HW INFO Link Down(1/2)
end
node-a:1#1 2026-11-29T15:28:37.657Z node-a CP1 - 0x0000c5ec - 00300001.193 DYNAMIC CLEAR GlobalRouter HW INFO Link Up(1/2)


node-a:1#^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 30s ✘ 130 
❯ nc 192.168.1.231 5003
��������1 2026-11-29T15:19:10.374Z node-b CP1 - 0x000145e5 - 00500001 DYNAMIC SET GlobalRouter BRIDGE INFO New MSTP CIST Root 0x0c22ce9d0000 for instance 0


node-b:1(config-if)#exi
exi
node-b:1(config)#

node-b:1(config)#
configure terminal
interface gigabitEthernet 1/2
shutdown
no shutdown
exit
end
node-b:1(config)#configure terminal
Enter configuration commands, one per line.  End with CNTL/Z.
node-b:1(config)#interface gigabitEthernet 1/2
node-b:1(config-if)#shutdown
node-b:1(config-if)#no shutdown
node-b:1(config-if)#exit
node-b:1(config)#1 2026-11-29T15:28:53.597Z node-b CP1 - 0x0000c5f9 - 00000000 GlobalRouter HW INFO Link Down(1/2). Port is disabled
1 2026-11-29T15:28:53.597Z node-b CP1 - 0x0000c5e7 - 00300001.193 DYNAMIC SET GlobalRouter HW INFO Link Down(1/2)

end
node-b:1#

node-b:1#^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 10s ✘ 130 
❯ nc 192.168.1.231 5009
��������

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

PC1> ping 10.30.100.12
ping 10.30.100.12

host (10.30.100.12) not reachable

PC1> ^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 37s ✘ 130 
❯ nc 192.168.1.231 5011
��������

PC2> show ip
show ip

NAME        : PC2[1]
IP/MASK     : 10.30.100.12/24
GATEWAY     : 0.0.0.0
DNS         : 
MAC         : 00:50:79:66:68:00
LPORT       : 20200
RHOST:PORT  : 127.0.0.1:20201
MTU         : 1500

PC2> ping 10.30.100.11
ping 10.30.100.11

host (10.30.100.11) not reachable

PC2> ^C

docker-projects/infra on ⎇ migration/proxmox [!?] via 🐍 v3.14.7 (.venv) took 15s ✘ 130 
❯ nc 192.168.1.231 5000
��������

node-a:1#

show i-sid mac-address-entry
show i-sid mac-address-entry 30100
show interfaces gigabitEthernet fdb-entry
node-a:1#
node-a:1#show i-sid mac-address-entry
************************************************************************************
                Command Execution Time: Sun Nov 29 15:30:13 2026 UTC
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
node-a:1#show i-sid mac-address-entry 30100
************************************************************************************
                Command Execution Time: Sun Nov 29 15:30:13 2026 UTC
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
node-a:1#
show interfaces gigabitEthernet fdb-entry
************************************************************************************
                Command Execution Time: Sun Nov 29 15:30:13 2026 UTC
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

node-a:1#

node-a:1#

node-a:1#show int gi state
show int gi state
************************************************************************************
                Command Execution Time: Sun Nov 29 15:30:26 2026 UTC
************************************************************************************

====================================================================================================
                                   Port State
====================================================================================================
PORT NUM   ADMINSTATUS  PORTSTATE   REASON        DATE               FA/Flex UNI
-----------------------------------------------------------------------------------------------------------
1/1        up           up          --            11/29/26 14:01:44  disable    
1/2        up           up          --            11/29/26 15:28:37  enable     
1/3        up           up          --            11/29/26 14:01:44  disable    
1/4        up           up          --            11/29/26 14:01:43  disable    
1/5        up           up          --            11/29/26 15:19:07  disable    
1/6        up           up          --            11/29/26 14:09:37  disable    
1/7        up           down        --            11/29/26 14:01:38  disable    
1/8        up           down        --            11/29/26 14:01:38  disable    
1/9        up           down        --            11/29/26 14:01:38  disable    
1/10       up           down        --            11/29/26 14:01:38  disable    
1/11       up           down        --            11/29/26 14:01:38  disable    
1/12       up           down        --            11/29/26 14:01:38  disable    
1/13       up           down        --            11/29/26 14:01:38  disable    
1/14       up           down        --            11/29/26 14:01:38  disable    
1/15       up           down        --            11/29/26 14:01:38  disable    
1/16       up           down        --            11/29/26 14:01:38  disable    
1/17       up           down        --            11/29/26 14:01:38  disable    
1/18       up           down        --            11/29/26 14:01:38  disable    
1/19       up           down        --            11/29/26 14:01:38  disable    
1/20       up           down        --            11/29/26 14:01:38  disable    
1/21       up           down        --            11/29/26 14:01:38  disable    
1/22       up           down        --            11/29/26 14:01:38  disable    
1/23       up           down        --            11/29/26 14:01:38  disable    
1/24       up           down        --            11/29/26 14:01:38  disable    
1/25       up           down        --            11/29/26 14:01:38  disable    
1/26       up           down        --            11/29/26 14:01:38  disable    

node-a:1#

node-a:1#show lldp n s
show lldp n s
************************************************************************************
                Command Execution Time: Sun Nov 29 15:30:30 2026 UTC
************************************************************************************

==========================================================================================================================================================================
                                                                          LLDP Neighbor Summary
==========================================================================================================================================================================
LOCAL          IP/IPv6                                  CHASSIS            REMOTE  
PORT    PROT   ADDR                                     ID                 PORT    SYSNAME                    SYSDESCR                                                    
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------
1/1     LLDP   169.254.157.1                            0c:22:ce:9d:00:00  1/1     node-b                    5520-24T-FabricEngine (9.4.0.0)                             
1/3     LLDP   169.254.157.1                            0c:22:ce:9d:00:00  1/3     node-b                    5520-24T-FabricEngine (9.4.0.0)                             
1/4     LLDP   169.254.157.1                            0c:22:ce:9d:00:00  1/4     node-b                    5520-24T-FabricEngine (9.4.0.0)                             
1/5     LLDP   169.254.157.1                            0c:22:ce:9d:00:00  1/5     node-b                    5520-24T-FabricEngine (9.4.0.0)                             
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------
Total Neighbors : 4
node-a:1#

node-a:1#show lldp n
show lldp n
************************************************************************************
                Command Execution Time: Sun Nov 29 15:30:33 2026 UTC
************************************************************************************

==========================================================================================
                                      LLDP Neighbor
==========================================================================================

Port: 1/1       Index    : 3    
                Protocol : LLDP
                ChassisId: MAC Address        0c:22:ce:9d:00:00
                PortId   : IfName             1/1
                SysName  : node-b
                SysCap   : Br / Br            
                PortDescr: Extreme Networks 5520-24T-FabricEngine - 1000BaseTX Port 1/1
                SysDescr : 5520-24T-FabricEngine (9.4.0.0)
                Address  : 169.254.157.1
           IPv6 Address  : 0:0:0:0:0:0:0:0

Port: 1/3       Index    : 2    
                Protocol : LLDP
                ChassisId: MAC Address        0c:22:ce:9d:00:00
                PortId   : IfName             1/3
                SysName  : node-b
                SysCap   : Br / Br            
                PortDescr: Extreme Networks 5520-24T-FabricEngine - 1000BaseTX Port 1/3
                SysDescr : 5520-24T-FabricEngine (9.4.0.0)
                Address  : 169.254.157.1
           IPv6 Address  : 0:0:0:0:0:0:0:0

Port: 1/4       Index    : 1    
                Protocol : LLDP
                ChassisId: MAC Address        0c:22:ce:9d:00:00
                PortId   : IfName             1/4
                SysName  : node-b
                SysCap   : Br / Br            
                PortDescr: Extreme Networks 5520-24T-FabricEngine - 1000BaseTX Port 1/4
                SysDescr : 5520-24T-FabricEngine (9.4.0.0)
                Address  : 169.254.157.1
           IPv6 Address  : 0:0:0:0:0:0:0:0

Port: 1/5       Index    : 4    
                Protocol : LLDP
                ChassisId: MAC Address        0c:22:ce:9d:00:00
                PortId   : IfName             1/5
                SysName  : node-b
                SysCap   : Br / Br            
                PortDescr: Extreme Networks 5520-24T-FabricEngine - 1000BaseTX Port 1/5
                SysDescr : 5520-24T-FabricEngine (9.4.0.0)
                Address  : 169.254.157.1
           IPv6 Address  : 0:0:0:0:0:0:0:0
------------------------------------------------------------------------------------------
Total Neighbors : 4
------------------------------------------------------------------------------------------
Capabilities Legend: (Supported/Enabled)
B= Bridge,    D= DOCSIS,    O= Other,     R= Repeater,
S= Station,   T= Telephone, W= WLAN,      r= Router
node-a:1#
```

---

