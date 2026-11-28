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

**About the lab ports.** A GNS3 Fabric Engine has all of its ports in software
(1/1-1/26 on the 5520-24T), but only **1/1-1/7 can be cabled**. So:

* items that only *configure* ports (A3, A5) use 1/8-1/24: they exist, they
  are just down, and that is all those tests need;
* items that need a host (A1) need a **free cabled port**. In the lab6
  topology fe-01 and fe-02 use all of 1/1-1/7, but **fe-03 and fe-04 use only
  1/1-1/5**, so 1/6 and 1/7 there are free. In another topology, pick any
  free port of 1/1-1/7 and write down which one you used.

If a command is refused with a message about **auto-sense**, run
`no auto-sense enable` on that port, run the command again, and keep both in
the output - that refusal is itself an answer to A3.

### A1. Where flex-UNI MACs are learned — **highest priority**
Unblocks: verification and the MAC check on the new switches (review finding 1,
idea 1).

**Part 1 - untagged (two VPCS hosts).** One VPCS on **fe-03 1/6**, one on
**fe-04 1/6**. The same config on both switches:

```
interface gigabitEthernet 1/6
default-vlan-id 0
flex-uni enable
no shutdown
exit
i-sid 30100 elan
untagged-traffic port 1/6
exit
```

VPCS: `ip 10.30.100.11/24` on the first, `ip 10.30.100.12/24` on the second,
then ping one from the other (a few pings, so both MACs are learned). Then on
**fe-03**, right after the ping:

```
❯ ssh rwa@10.99.0.13                                                                             
rwa@10.99.0.13's password: 

fe-03:1>
fe-03:1>
fe-03:1>ena
fe-03:1#
fe-03:1#show i-sid mac-address-entry
************************************************************************************
                Command Execution Time: Sat Nov 28 14:32:36 2026 UTC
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
fe-03:1#show i-sid mac-address-entry port 1/6
************************************************************************************
                Command Execution Time: Sat Nov 28 14:32:36 2026 UTC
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
fe-03:1#show interfaces gigabitEthernet fdb-entry
************************************************************************************
                Command Execution Time: Sat Nov 28 14:32:36 2026 UTC
************************************************************************************

====================================================================================================
                                    Port Fdb
====================================================================================================
VLAN            MAC                           SMLT  
ID   STATUS     ADDRESS            INTERFACE  REMOTE
-----------------------------------------------------------------------------------------------------------
4051 self       02:00:11:ff:ff:ff  Port-1/1      false 
4051 self       02:00:12:ff:ff:ff  Port-1/2      false 
4051 self       02:00:14:ff:ff:ff  Port-1/2      false 
4051 self       0c:8b:db:df:00:84  Port-1/2      false 
4051 self       0c:d7:25:10:00:84  Port-1/2      false 
4051 self       0c:f1:32:f1:00:84  Port-1/1      false 
4052 self       02:00:11:ff:ff:ff  Port-1/1      false 
4052 self       02:00:12:ff:ff:ff  Port-1/2      false 
4052 self       02:00:14:ff:ff:ff  Port-1/1      false 
4052 self       0c:8b:db:df:00:84  Port-1/2      false 
4052 self       0c:d7:25:10:00:84  Port-1/1      false 
4052 self       0c:f1:32:f1:00:84  Port-1/1      false 

c: customer vid   u: untagged-traffic

                    
12 out of 16 entries in all fdb(s) displayed.

fe-03:1#how interfaces gigabitEthernet fdb-entry 1/6
         ^
% Invalid input detected at '^' marker.
fe-03:1#show vlan mac-address-entry
************************************************************************************
                Command Execution Time: Sat Nov 28 14:32:36 2026 UTC
************************************************************************************

=======================================================================================================
                                               Vlan Fdb
=======================================================================================================
VLAN            MAC                                   SMLT                       
ID   STATUS     ADDRESS            INTERFACE          REMOTE   TUNNEL            
-------------------------------------------------------------------------------------------------------
4051 self       02:00:11:ff:ff:ff  Port-1/1           false    -                 
4051 self       02:00:12:ff:ff:ff  Port-1/2           false    -                 
4051 self       02:00:13:ff:ff:ff  Port-cpp           false    -                 
4051 self       02:00:14:ff:ff:ff  Port-1/2           false    -                 
4051 self       09:00:2b:00:00:05  Port-cpp           false    -                 
4051 self       0c:8b:db:df:00:84  Port-1/2           false    -                 
4051 self       0c:d7:25:10:00:84  Port-1/2           false    -                 
4051 self       0c:ec:14:b2:00:84  Port-cpp           false    -                 
4051 self       0c:f1:32:f1:00:84  Port-1/1           false    -                 
4052 self       02:00:11:ff:ff:ff  Port-1/1           false    -                 
4052 self       02:00:12:ff:ff:ff  Port-1/2           false    -                 
4052 self       02:00:13:ff:ff:ff  Port-cpp           false    -                 
4052 self       02:00:14:ff:ff:ff  Port-1/1           false    -                 

4052 self       09:00:2b:00:00:05  Port-cpp           false    -                 
4052 self       0c:8b:db:df:00:84  Port-1/2           false    -                 
4052 self       0c:d7:25:10:00:84  Port-1/1           false    -                 
4052 self       0c:ec:14:b2:00:84  Port-cpp           false    -                 
4052 self       0c:f1:32:f1:00:84  Port-1/1           false    -                 

c: customer vid   u: untagged-traffic

18 out of 18 entries in all fdb(s) displayed.

Total peer MAC move count : 0

fe-03:1#how interfaces gigabitEthernet i-sid
         ^
% Invalid input detected at '^' marker.
fe-03:1#
```

Output (fe-03):

```text

```

**Part 2 - tagged, optional (another FE node as the tagged host).** VPCS cannot
send tagged frames, but a Fabric Engine node can: a VLAN with an IP address on
a tagged port is a host that tags. Add one more FE node (`host-fe`), cable its
1/1 to **fe-04 1/7**, and on `host-fe`:

```
vlan create 101 type port-mstprstp 0
interface gigabitEthernet 1/1
encapsulation dot1q
no shutdown
exit
vlan members add 101 1/1
interface vlan 101
ip address 10.30.100.50 255.255.255.0
exit
```

On **fe-04**:

```
interface gigabitEthernet 1/7
encapsulation dot1q
default-vlan-id 0
flex-uni enable
no shutdown
exit
i-sid 30100 elan
c-vid 101 port 1/7
exit
```

From the VPCS on fe-03, `ping 10.30.100.50`. Then on **fe-04** the same six
commands as above, with port `1/7` instead of `1/6`:

Output (fe-04):

```
wtf?

```

### A2. The real LACP MLT syntax — **quick win**
Unblocks: review finding 3 (generated LACP MLTs).

In the lab6 topology fe-01 has an LACP MLT (MLT 10, `lacp-to-peer`, ports
1/6-1/7). On fe-01 (if your topology differs: whichever switch has an LACP MLT):

```
show running-config
show lacp
show lacp interface gigabitEthernet 1/6-1/7
show mlt
```

The full `show running-config` is fine; it is a lab box.

Output (fe-01):

```text
fe-01:1(config)#show run
************************************************************************************
                Command Execution Time: Sat Nov 28 14:39:11 2026 UTC
************************************************************************************
Preparing to Display Configuration...
#
# Sat Nov 28 14:39:11 2026 UTC
# box type             : 5520-24T-FabricEngine
# software version     : 9.4.0.0
# cli mode             : ECLI
#

#Card Info : 

#  Slot 1 : 
#       CardType          : 5520-24T-FabricEngine
#       CardDescription   : 5520-24T-FabricEngine
#       CardSerial#       : SIM32F1-0000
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

prompt "fe-01"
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

interface GigabitEthernet 1/1
encapsulation dot1q

exit
interface GigabitEthernet 1/2
encapsulation dot1q

exit
interface GigabitEthernet 1/3
encapsulation dot1q

exit

#
# ISIS SPBM CONFIGURATION
#

router isis
spbm 1
spbm 1 nick-name 0.00.11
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

no auto-sense dhcp-detection
auto-sense auto-mlt enable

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


#
# VLAN CONFIGURATION
#

vlan members remove 1 1/1-1/26 portmember
vlan create 40 name "servers" type port-mstprstp 0 
vlan members 40 1/4 portmember
vlan i-sid 40 20040
vlan create 4048 name "onboarding-vlan" type pvlan-mstprstp 0 secondary 4049
vlan i-sid 4048 15999999
vlan create 4051 name "bvlan-1" type spbm-bvlan
vlan create 4052 name "bvlan-2" type spbm-bvlan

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
ip address 10.99.0.11/24
ip route 0.0.0.0/0 next-hop 10.99.0.1 weight 300
enable
exit
mgmt vlan 4048
mac-offset 0
enable
exit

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


#
# PORT CONFIGURATION - PHASE II
#

interface GigabitEthernet 1/1
default-vlan-id 0
no shutdown
isis
isis spbm 1
isis enable
no spanning-tree mstp force-port-state enable
no spanning-tree mstp msti 62 force-port-state enable
exit
interface GigabitEthernet 1/2
default-vlan-id 0
no shutdown
isis
isis spbm 1
isis enable
no spanning-tree mstp force-port-state enable
no spanning-tree mstp msti 62 force-port-state enable
exit
interface GigabitEthernet 1/3
default-vlan-id 0
no shutdown
isis
isis spbm 1
isis enable
no spanning-tree mstp force-port-state enable
no spanning-tree mstp msti 62 force-port-state enable
exit
interface GigabitEthernet 1/4
no shutdown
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
auto-sense enable
no shutdown
exit
interface GigabitEthernet 1/19
auto-sense enable
no shutdown
exit
interface GigabitEthernet 1/20
auto-sense enable
no shutdown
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
manual-area 49.0001 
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


#
# DHCP SNOOPING BINDING CONFIGURATION
#


#
# GLOBAL AUTO-SENSE CONFIGURATION - PHASE II
#

no auto-sense guest-isid enable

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



fe-01:1(config)#
```

### A3. Paste test on a fresh node — **finds what the generator gets wrong**
Unblocks: review finding 4 (auto-sense), finding 3, the three `[UNVERIFIED]`
lines, and the auto-sense part of `--preflight`.

The test configs use ports 1/1-1/2 and 1/18-1/20 and never need a cable: down
ports take configuration like up ones.

1. Add one **new, untouched** FE 9.4 node (factory default; configure nothing,
   not even a sysname). First:
   ```
   show running-config
   show interfaces gigabitEthernet state
   show auto-sense ?
   show interfaces gigabitEthernet auto-sense
   show i-sid
   ```
   (`show auto-sense ?` only lists which auto-sense show commands this release
   has. Run the one about ports or onboarding as well.)

   Output (fresh node, before):

   ```text
Login: rwa
rwa
Password: rwa
***


        This is an initial attempt using the default password.
        Please change the password to continue.

Enter the New password : rwa
***
Re-enter the New password : rwa
***

Password changed successfully

5520-24T-FabricEngine:1>

5520-24T-FabricEngine:1>1 2026-11-28T14:43:12.038Z 5520-24T-FabricEngine CP1 - 0x000305c2 - 00000000 GlobalRouter SW INFO Password modified for user rwa



5520-24T-FabricEngine:1>

1 2026-11-28T14:43:12.046Z 5520-24T-FabricEngine CP1 - 0x000305ca - 00000000 GlobalRouter SW INFO user rwa connected via console port
5520-24T-FabricEngine:1>

5
520-24T-FabricEngine:1>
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
5520-24T-FabricEngine:1>ena
ena
5520-24T-FabricEngine:1#con t
con t
Enter configuration commands, one per line.  End with CNTL/Z.
5520-24T-FabricEngine:1(config)#logg screen
logg screen
Screen logging is on
5520-24T-FabricEngine:1(config)#   show running-config
   show interfaces gigabitEthernet state
   show auto-sense ?
   show interfaces gigabitEthernet auto-sense
   show i-sid   show running-config

Preparing to Display Configuration...
************************************************************************************
                Command Execution Time: Sat Nov 28 14:43:33 2026 UTC
************************************************************************************
#
# Sat Nov 28 14:43:33 2026 UTC
# box type             : 5520-24T-FabricEngine
# software version     : 9.4.0.0
# cli mode             : ECLI
#

#Card Info : 

#  Slot 1 : 
#       CardType          : 5520-24T-FabricEngine
#       CardDescription   : 5520-24T-FabricEngine
#       CardSerial#       : SIM78F5-0000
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


#
# PORT CONFIGURATION - PHASE II
#

interface GigabitEthernet 1/1
auto-sense enable
no shutdown
exit
interface GigabitEthernet 1/2
auto-sense enable
no shutdown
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
auto-sense enable
no shutdown
exit
interface GigabitEthernet 1/19
auto-sense enable
no shutdown
exit
interface GigabitEthernet 1/20

auto-sense enable   
no shutdown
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



5520-24T-FabricEngine:1(config)# auto-sense ?
  access-diffserv  Sets the diff-srv type as "access" for a port
  auto-mlt         ISIS Auto-mlt NNI configuration parameters
  data             Configure auto-sense data traffic information
  dhcp-detection   Enable dhcp server detection
  eapol            Configure eapol information
  fa               Configure autosense fabric attach information
  guest-isid       Control whether a guest-isid will be used
  isis             Configure auto-sense isis information
  link-debounce    Configure auto-sense link-debounce
  onboarding       Configure auto-sense onboarding traffic information
  qos              Qos interface configurations
  sd-wan           Configure auto-sense SD-WAN settings
  voice            Configure auto-sense phone information
  wait-interval    Configure auto-sense wait interval information
5520-24T-FabricEngine:1(config)# auto-sense 
                                            ^
% Incomplete command.  See '^' marker.
5520-24T-FabricEngine:1(config)#   show interfaces gigabitEthernet auto-sense
************************************************************************************
                Command Execution Time: Sat Nov 28 14:43:33 2026 UTC
************************************************************************************

====================================================================================================
                                Port Auto-sense
====================================================================================================
-----------------------------------------------------------------------------------------------------------
PORT     AUTO-SENSE   AUTO-SENSE         AUTO-SENSE       AUTO-SENSE         AUTO-SENSE  
NUM      STATUS       STATE              PORT-DATA-ISID   PORT-WAIT-INTERVAL NO-NNI      
-----------------------------------------------------------------------------------------------------------
1/1      Enable       DOWN               --               35                 Disable     
1/2      Enable       DOWN               --               35                 Disable     
1/3      Enable       DOWN               --               35                 Disable     
1/4      Enable       DOWN               --               35                 Disable     
1/5      Enable       DOWN               --               35                 Disable     
1/6      Enable       DOWN               --               35                 Disable     
1/7      Enable       DOWN               --               35                 Disable     
1/8      Enable       DOWN               --               35                 Disable     
1/9      Enable       DOWN               --               35                 Disable     
1/10     Enable       DOWN               --               35                 Disable     
1/11     Enable       DOWN               --               35                 Disable     
1/12     Enable       DOWN               --               35                 Disable     

1/13     Enable       DOWN               --               35                 Disable     
1/14     Enable       DOWN               --               35                 Disable     
1/15     Enable       DOWN               --               35                 Disable     
1/16     Enable       DOWN               --               35                 Disable     
1/17     Enable       DOWN               --               35                 Disable     
1/18     Enable       DOWN               --               35                 Disable     
1/19     Enable       DOWN               --               35                 Disable     
1/20     Enable       DOWN               --               35                 Disable     
1/21     Enable       DOWN               --               35                 Disable     
1/22     Enable       DOWN               --               35                 Disable     
1/23     Enable       DOWN               --               35                 Disable     
1/24     Enable       DOWN               --               35                 Disable     
1/25     Enable       DOWN               --               35                 Disable     
1/26     Enable       DOWN               --               35                 Disable     

5520-24T-FabricEngine:1(config)#  show i-sid
************************************************************************************
                Command Execution Time: Sat Nov 28 14:43:33 2026 UTC
************************************************************************************

==================================================================================================================================
                                                            Isid Info
==================================================================================================================================
ISID      ISID              PORT               MLT                ORIGIN                      ISID                            
ID        TYPE     VLANID   INTERFACES         INTERFACES                                     NAME                            
----------------------------------------------------------------------------------------------------------------------------------
15999999  CVLAN    4048     -                  -                  C  ---  -  ---  -  -  --    Onboarding I-SID                
16777001  ELAN     N/A      -                  -                  C  ---  -  ---  -  -  --    FAN-ISID                        

c: customer vid    u: untagged-traffic

All 2 out of 2 Total Num of i-sids displayed

ORIGIN Legend:
C: manually configured; D: discovered by FA or EPT; M: FA management; E: discovered by EAP
A: auto-sense; R: multi-area redist; RV: radius created vlan; S: static routed multicast
l: discover by local switch  r: discover by remote VIST switch
5520-24T-FabricEngine:1(config)#

5520-24T-FabricEngine:1(config)#show int gi auto-sense
show int gi auto-sense
************************************************************************************
                Command Execution Time: Sat Nov 28 14:45:14 2026 UTC
************************************************************************************

====================================================================================================
                                Port Auto-sense
====================================================================================================
-----------------------------------------------------------------------------------------------------------
PORT     AUTO-SENSE   AUTO-SENSE         AUTO-SENSE       AUTO-SENSE         AUTO-SENSE  
NUM      STATUS       STATE              PORT-DATA-ISID   PORT-WAIT-INTERVAL NO-NNI      
-----------------------------------------------------------------------------------------------------------
1/1      Enable       DOWN               --               35                 Disable     
1/2      Enable       DOWN               --               35                 Disable     
1/3      Enable       DOWN               --               35                 Disable     
1/4      Enable       DOWN               --               35                 Disable     
1/5      Enable       DOWN               --               35                 Disable     
1/6      Enable       DOWN               --               35                 Disable     
1/7      Enable       DOWN               --               35                 Disable     
1/8      Enable       DOWN               --               35                 Disable     
1/9      Enable       DOWN               --               35                 Disable     
1/10     Enable       DOWN               --               35                 Disable     
1/11     Enable       DOWN               --               35                 Disable     
1/12     Enable       DOWN               --               35                 Disable     

--More-- (q = quit) q
5520-24T-FabricEngine:1(config)#
   ```

2. `enable`, `configure terminal`, then paste `docs/lab/paste-test-lab-a.cfg`
   **as is**. Every refused line matters, so paste the whole session.

   Output (the paste):

   ```text
5520-24T-FabricEngine:1(config)#
# ==========================================================================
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
#   - 'c-vid <vlan> mlt <id>' / 'untagged-traffic mlt <id>': the parser knows the form, no captured config shows it
#   - 'encapsulation dot1q' inside 'interface mlt': not in any capture
#   - LACP member ports: a captured LACP MLT had no 'mlt N member' line, so VOSS may add LACP members from the port side ('lacp key/aggregation' on the port) instead
# =============================================================

#
# MLT CONFIGURATION
#

# MLT 401 "f11" - id/name from the plan (4xx of the first port)
#   was: ers-1 MLT 1
#   carried VLAN(s): 2200
mlt 401 enable name "f11"
mlt 401 member 1/1

# MLT 402 "f12" - id/name from the plan (4xx of the first port)
#   was: ers-1 MLT 2
#   carried VLAN(s): 2200
mlt 402 enable name "f12"
mlt 402 member 1/2

#
# MLT INTERFACE CONFIGURATION
#

interface mlt 401
smlt
lacp enable key 401
flex-uni enable
# [UNVERIFIED] encapsulation on an MLT
encapsulation dot1q
exit

interface mlt 402
smlt
flex-uni enable
# [UNVERIFIED] encapsulation on an MLT
encapsulation dot1q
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
# [UNVERIFIED] LACP member port: check whether 'lacp key/aggregation' is needed here
no shutdown
exit

# 1/2 <- ers-1 1/7 - dual-homed (MLT 2 on ers-1/2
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
untagged-traffic port 1/18,1/19,1/20
exit

# from the old switch / the fabric
i-sid 2502200 elan
c-vid 2200 mlt 401
c-vid 2200 mlt 402
exit

# from the old switch / the fabric
i-sid 2510735 elan
c-vid 735 port 1/20
exit

5520-24T-FabricEngine:1(config)#$========================================================         
5520-24T-FabricEngine:1(config)## NEW SWITCH CONFIG - lab-a - GENERATED, REVIEW BEFORE PASTING
5520-24T-FabricEngine:1(config)## From the plan: 5 link(s) from ers-1; SMLT peer lab-b
5520-24T-FabricEngine:1(config)#$orts 1/1-1/20; the last 4 are uplinks and are not touched.       
5520-24T-FabricEngine:1(config)##
5520-24T-FabricEngine:1(config)#$ ONLY the MLTs, the ports and the flex-UNI I-SID services.       
5520-24T-FabricEngine:1(config)#$, on purpose: everything ZTP set (domain, DNS, syslog, SSH, SNMP,
5520-24T-FabricEngine:1(config)## mgmt) and the vIST / NNI uplinks.
5520-24T-FabricEngine:1(config)## Apply after review: enable / configure terminal / <paste> / end
5520-24T-FabricEngine:1(config)##
5520-24T-FabricEngine:1(config)## UNVERIFIED - no real capture shows these yet; check them on the
5520-24T-FabricEngine:1(config)## first switch before pasting the rest:
5520-24T-FabricEngine:1(config)#$mlt <id>': the parser knows the form, no captured config shows it
5520-24T-FabricEngine:1(config)#$apsulation dot1q' inside 'interface mlt': not in any capture     
5520-24T-FabricEngine:1(config)#$s from the port side ('lacp key/aggregation' on the port) instead
5520-24T-FabricEngine:1(config)#$========================================================         
5520-24T-FabricEngine:1(config)#
5520-24T-FabricEngine:1(config)##
5520-24T-FabricEngine:1(config)## MLT CONFIGURATION
5520-24T-FabricEngine:1(config)##
5520-24T-FabricEngine:1(config)#
5520-24T-FabricEngine:1(config)## MLT 401 "f11" - id/name from the plan (4xx of the first port)
5520-24T-FabricEngine:1(config)##   was: ers-1 MLT 1
5520-24T-FabricEngine:1(config)##   carried VLAN(s): 2200
5520-24T-FabricEngine:1(config)#mlt 401 enable name "f11"
5520-24T-FabricEngine:1(config)#mlt 401 member 1/1

Error: Manual configuration not allowed on Auto-Sense port

5520-24T-FabricEngine:1(config)#
5520-24T-FabricEngine:1(config)## MLT 402 "f12" - id/name from the plan (4xx of the first port)
5520-24T-FabricEngine:1(config)##   was: ers-1 MLT 2
5520-24T-FabricEngine:1(config)##   carried VLAN(s): 2200
5520-24T-FabricEngine:1(config)#mlt 402 enable name "f12"
5520-24T-FabricEngine:1(config)#mlt 402 member 1/2

Error: Manual configuration not allowed on Auto-Sense port

5520-24T-FabricEngine:1(config)#
5520-24T-FabricEngine:1(config)##
5520-24T-FabricEngine:1(config)## MLT INTERFACE CONFIGURATION
5520-24T-FabricEngine:1(config)##
5520-24T-FabricEngine:1(config)#
5520-24T-FabricEngine:1(config)#interface mlt 401
5520-24T-FabricEngine:1(config-mlt)#smlt

INFO : The spanning tree protocol is disabled on the MLT port(s)
while configured with SMLT!

WARNING: If LACP is configured for SMLT, The same LACP smlt-sys-id must be configured on both sides.

5520-24T-FabricEngine:1(config-mlt)#lacp enable key 401
5520-24T-FabricEngine:1(config-mlt)#flex-uni enable
5520-24T-FabricEngine:1(config-mlt)## [UNVERIFIED] encapsulation on an MLT
5520-24T-FabricEngine:1(config-mlt)#encapsulation dot1q
                                      ^
% Invalid input detected at '^' marker.
5520-24T-FabricEngine:1(config-mlt)#exit
5520-24T-FabricEngine:1(config)#
5520-24T-FabricEngine:1(config)#interface mlt 402
5520-24T-FabricEngine:1(config-mlt)#smlt

INFO : The spanning tree protocol is disabled on the MLT port(s)
while configured with SMLT!

WARNING: If LACP is configured for SMLT, The same LACP smlt-sys-id must be configured on both sides.

5520-24T-FabricEngine:1(config-mlt)#flex-uni enable
5520-24T-FabricEngine:1(config-mlt)## [UNVERIFIED] encapsulation on an MLT
5520-24T-FabricEngine:1(config-mlt)#encapsulation dot1q
                                      ^
% Invalid input detected at '^' marker.
5520-24T-FabricEngine:1(config-mlt)#exit
5520-24T-FabricEngine:1(config)#
5520-24T-FabricEngine:1(config)##
5520-24T-FabricEngine:1(config)## PORT CONFIGURATION - PHASE I
5520-24T-FabricEngine:1(config)##
5520-24T-FabricEngine:1(config)#
5520-24T-FabricEngine:1(config)#interface GigabitEthernet 1/18
5520-24T-FabricEngine:1(config-if)#encapsulation dot1q

 Warning: Auto-Sense will be disabled before enabling tagging on port. 
5520-24T-FabricEngine:1(config-if)#exit
5520-24T-FabricEngine:1(config)#
5520-24T-FabricEngine:1(config)#interface GigabitEthernet 1/20
5520-24T-FabricEngine:1(config-if)#encapsulation dot1q

 Warning: Auto-Sense will be disabled before enabling tagging on port. 
5520-24T-FabricEngine:1(config-if)#exit
5520-24T-FabricEngine:1(config)#
1 2026-11-28T14:46:08.199Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/18 entered OFF state
5520-24T-FabricEngine:1(config)##
5520-24T-FabricEngine:1(config)## PORT CONFIGURATION - PHASE II
5520-24T-FabricEngine:1(config)##
5520-24T-FabricEngine:1(config)#
5520-24T-FabricEngine:1(config)## 1/1 <- ers-1 1/5 - dual-homed (MLT 1 on ers-1)
1 2026-11-28T14:46:08.606Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/20 entered OFF state
5520-24T-FabricEngine:1(config)#interface GigabitEthernet 1/1
5520-24T-FabricEngine:1(config-if)#$t: check whether 'lacp key/aggregation' is needed here        
5520-24T-FabricEngine:1(config-if)#no shutdown
5520-24T-FabricEngine:1(config-if)#exit
5520-24T-FabricEngine:1(config)#
5520-24T-FabricEngine:1(config)## 1/2 <- ers-1 1/7 - dual-homed (MLT 2 on ers-1)
5520-24T-FabricEngine:1(config)#interface GigabitEthernet 1/2
5520-24T-FabricEngine:1(config-if)#no shutdown
5520-24T-FabricEngine:1(config-if)#exit
5520-24T-FabricEngine:1(config)#
5520-24T-FabricEngine:1(config)## 1/18 <- ers-1 1/6 - single-homed
5520-24T-FabricEngine:1(config)#interface GigabitEthernet 1/18
5520-24T-FabricEngine:1(config-if)#default-vlan-id 0
5520-24T-FabricEngine:1(config-if)#flex-uni enable
5520-24T-FabricEngine:1(config-if)## [!] was admin-down on the old switch
5520-24T-FabricEngine:1(config-if)#shutdown
5520-24T-FabricEngine:1(config-if)#slpp-guard enable timeout 0
5520-24T-FabricEngine:1(config-if)#spanning-tree mstp edge-port true

Info: Port-1/18, changing edge-port setting success

Warning: Admin Edge Port status changes will take effect
         only after the port is bounced!

5520-24T-FabricEngine:1(config-if)#exit
5520-24T-FabricEngine:1(config)#
5520-24T-FabricEngine:1(config)## 1/19 <- ers-1 1/3 - single-homed
5520-24T-FabricEngine:1(config)#interface GigabitEthernet 1/19
5520-24T-FabricEngine:1(config-if)#default-vlan-id 0
5520-24T-FabricEngine:1(config-if)#flex-uni enable

 Warning: Auto-Sense will be disabled before enabling FLEX-UNI on port. 
5520-24T-FabricEngine:1(config-if)#no shutdown
1 2026-11-28T14:46:10.920Z 5520-24T-FabricEngine CP1 - 0x0000c5e7 - 00300001.209 DYNAMIC SET GlobalRouter HW INFO Link Down(1/18)
1 2026-11-28T14:46:11.129Z 5520-24T-FabricEngine CP1 - 0x0000c5d3 - 00000000 GlobalRouter HW INFO Admin Edge Port status changes will take effect only after the port is bounced.
5520-24T-FabricEngine:1(config-if)#slpp-guard enable timeout 0
5520-24T-FabricEngine:1(config-if)#spanning-tree mstp edge-port true

Info: Port-1/19, changing edge-port setting success

Warning: Admin Edge Port status changes will take effect
         only after the port is bounced!

5520-24T-FabricEngine:1(config-if)#exit
5520-24T-FabricEngine:1(config)#
5520-24T-FabricEngine:1(config)## 1/20 <- ers-1 1/1 - single-homed
1 2026-11-28T14:46:11.732Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/19 entered OFF state
5520-24T-FabricEngine:1(config)#interface GigabitEthernet 1/20
5520-24T-FabricEngine:1(config-if)#default-vlan-id 0
5520-24T-FabricEngine:1(config-if)#name "desk-12"
5520-24T-FabricEngine:1(config-if)#flex-uni enable
5520-24T-FabricEngine:1(config-if)#no shutdown
1 2026-11-28T14:46:12.039Z 5520-24T-FabricEngine CP1 - 0x0000c5d3 - 00000000 GlobalRouter HW INFO Admin Edge Port status changes will take effect only after the port is bounced.
5520-24T-FabricEngine:1(config-if)#slpp-guard enable timeout 0
5520-24T-FabricEngine:1(config-if)#spanning-tree mstp edge-port true

Info: Port-1/20, changing edge-port setting success

Warning: Admin Edge Port status changes will take effect
         only after the port is bounced!

5520-24T-FabricEngine:1(config-if)#exit
5520-24T-FabricEngine:1(config)#
5520-24T-FabricEngine:1(config)##
5520-24T-FabricEngine:1(config)## I-SID CONFIGURATION
5520-24T-FabricEngine:1(config)##
5520-24T-FabricEngine:1(config)#$on 1/19 (old ers-1 1/3): reserved estate-wide - not configured   
5520-24T-FabricEngine:1(config)#
5520-24T-FabricEngine:1(config)## from the old switch / the fabric
1 2026-11-28T14:46:13.048Z 5520-24T-FabricEngine CP1 - 0x0000c5d3 - 00000000 GlobalRouter HW INFO Admin Edge Port status changes will take effect only after the port is bounced.
5520-24T-FabricEngine:1(config)#i-sid 2500695 elan
5520-24T-FabricEngine:1(elan:2500695)#c-vid 695 port 1/18
5520-24T-FabricEngine:1(elan:2500695)#untagged-traffic port 1/18,1/19,1/20

Error: Switched UNI/Fabric Attach/EAPoL port cannot be configured for different c-vid for same I-SID or VNID

5520-24T-FabricEngine:1(elan:2500695)#exit
5520-24T-FabricEngine:1(config)#
5520-24T-FabricEngine:1(config)## from the old switch / the fabric
5520-24T-FabricEngine:1(config)#i-sid 2502200 elan
5520-24T-FabricEngine:1(elan:2502200)#c-vid 2200 mlt 401
5520-24T-FabricEngine:1(elan:2502200)#c-vid 2200 mlt 402
5520-24T-FabricEngine:1(elan:2502200)#exit
5520-24T-FabricEngine:1(config)#
5520-24T-FabricEngine:1(config)## from the old switch / the fabric
5520-24T-FabricEngine:1(config)#i-sid 2510735 elan
5520-24T-FabricEngine:1(elan:2510735)#c-vid 735 port 1/20
5520-24T-FabricEngine:1(elan:2510735)#exit
5520-24T-FabricEngine:1(config)#
   ```

3. Afterwards:
   ```
   show running-config
   show mlt
   show interfaces gigabitEthernet i-sid
   show i-sid
   ```

   Output (fresh node, after):

   ```text
5520-24T-FabricEngine:1(config)#

5520-24T-FabricEngine:1(config)#

5520-24T-FabricEngine:1(config)#

5520-24T-FabricEngine:1(config)#

5520-24T-FabricEngine:1(config)#

5520-24T-FabricEngine:1(config)#
   show running-config
   show mlt
   show interfaces gigabitEthernet i-sid
   show i-sid

5520-24T-FabricEngine:1(config)#   show running-config
Preparing to Display Configuration...
************************************************************************************
                Command Execution Time: Sat Nov 28 14:46:46 2026 UTC
************************************************************************************
#
# Sat Nov 28 14:46:46 2026 UTC
# box type             : 5520-24T-FabricEngine
# software version     : 9.4.0.0
# cli mode             : ECLI
#

#Card Info : 

#  Slot 1 : 
#       CardType          : 5520-24T-FabricEngine
#       CardDescription   : 5520-24T-FabricEngine
#       CardSerial#       : SIM78F5-0000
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
auto-sense enable
no shutdown
exit
interface GigabitEthernet 1/2
auto-sense enable
no shutdown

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



5520-24T-FabricEngine:1(config)#id
                                 ^
% Invalid input detected at '^' marker.
5520-24T-FabricEngine:1(config)#   show i-sid
************************************************************************************
                Command Execution Time: Sat Nov 28 14:46:46 2026 UTC
************************************************************************************

==================================================================================================================================
                                                            Isid Info
==================================================================================================================================
ISID      ISID              PORT               MLT                ORIGIN                      ISID                            
ID        TYPE     VLANID   INTERFACES         INTERFACES                                     NAME                            
----------------------------------------------------------------------------------------------------------------------------------
2500695   ELAN     N/A      c695:1/18          -                  C  ---  -  ---  -  -  --    ISID-2500695                    
2502200   ELAN     N/A      -                  c2200:401-402      C  ---  -  ---  -  -  --    ISID-2502200                    
2510735   ELAN     N/A      c735:1/20          -                  C  ---  -  ---  -  -  --    ISID-2510735                    
15999999  CVLAN    4048     -                  -                  C  ---  -  ---  -  -  --    Onboarding I-SID                
16777001  ELAN     N/A      -                  -                  C  ---  -  ---  -  -  --    FAN-ISID                        

c: customer vid    u: untagged-traffic

All 5 out of 5 Total Num of i-sids displayed

ORIGIN Legend:
C: manually configured; D: discovered by FA or EPT; M: FA management; E: discovered by EAP
A: auto-sense; R: multi-area redist; RV: radius created vlan; S: static routed multicast

--More-- (q = quit) 
l: discover by local switch  r: discover by remote VIST switch

--More-- (q = quit) 
5520-24T-FabricEngine:1(config)#


5520-24T-FabricEngine:1(config)#

5520-24T-FabricEngine:1(config)#
5520-24T-FabricEngine:1(config)#
   ```

4. Only if MLT 401 (the LACP one) was refused: paste this and run the four
   commands of step 3 again.
   ```
   no mlt 401
   mlt 401 enable name "f11"
   interface mlt 401
   smlt
   lacp enable key 401
   flex-uni enable
   exit
   interface gigabitEthernet 1/1
   lacp key 401 aggregation enable
   lacp enable
   exit
   ```

   Output (alternative LACP syntax):

   ```text
5520-24T-FabricEngine:1(config)#int gi 1/1-1/26
int gi 1/1-1/26
5520-24T-FabricEngine:1(config-if)#no auto-sense ena
no auto-sense ena
5520-24T-FabricEngine:1(config-if)#

5520-24T-FabricEngine:1(config-if)#1 2026-11-28T14:47:30.392Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/1 entered OFF state
1 2026-11-28T14:47:30.392Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/2 entered OFF state
1 2026-11-28T14:47:30.392Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/3 entered OFF state
1 2026-11-28T14:47:30.392Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/4 entered OFF state
1 2026-11-28T14:47:30.392Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/5 entered OFF state
1 2026-11-28T14:47:30.392Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/6 entered OFF state
1 2026-11-28T14:47:30.392Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/7 entered OFF state
1 2026-11-28T14:47:30.392Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/8 entered OFF state
1 2026-11-28T14:47:30.392Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/9 entered OFF state
1 2026-11-28T14:47:30.392Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/10 entered OFF state
1 2026-11-28T14:47:30.393Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/11 entered OFF state
1 2026-11-28T14:47:30.393Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/12 entered OFF state
1 2026-11-28T14:47:30.393Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/13 entered OFF state
1 2026-11-28T14:47:30.393Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/14 entered OFF state
1 2026-11-28T14:47:30.393Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/15 entered OFF state
1 2026-11-28T14:47:30.393Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/16 entered OFF state
1 2026-11-28T14:47:30.393Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/17 entered OFF state
1 2026-11-28T14:47:30.393Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/21 entered OFF state
1 2026-11-28T14:47:30.393Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/22 entered OFF state
1 2026-11-28T14:47:30.393Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/23 entered OFF state
1 2026-11-28T14:47:30.393Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/24 entered OFF state
1 2026-11-28T14:47:30.393Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/25 entered OFF state
1 2026-11-28T14:47:30.393Z 5520-24T-FabricEngine CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/26 entered OFF state


5520-24T-FabricEngine:1(config-if)#


5520-24T-FabricEngine:1(config-if)#
5520-24T-FabricEngine:1(config-if)#

5520-24T-FabricEngine:1(config-if)#exi
exi
5520-24T-FabricEngine:1(config)#

5520-24T-FabricEngine:1(config)#

5520-24T-FabricEngine:1(config)#

5520-24T-FabricEngine:1(config)#

5520-24T-FabricEngine:1(config)#


5520-24T-FabricEngine:1(config)#
5520-24T-FabricEngine:1(config)#   no mlt 401
   mlt 401 enable name "f11"
   interface mlt 401
   smlt
   lacp enable key 401
   flex-uni enable
   exit
   interface gigabitEthernet 1/1
   lacp key 401 aggregation enable
   lacp enable
   exit
   no mlt 401

Error: Cannot delete flex-uni/Fabric Attach enabled MLT

5520-24T-FabricEngine:1(config)#   mlt 401 enable name "f11"

Error: Entry already exists

5520-24T-FabricEngine:1(config)#   interface mlt 401
5520-24T-FabricEngine:1(config-mlt)#   smlt

Error: SMLT is already configured on this MLT.

5520-24T-FabricEngine:1(config-mlt)#   lacp enable key 401
5520-24T-FabricEngine:1(config-mlt)#   flex-uni enable

Error: Attribute field already configured to the same value.

5520-24T-FabricEngine:1(config-mlt)#   exit
5520-24T-FabricEngine:1(config)#   interface gigabitEthernet 1/1
5520-24T-FabricEngine:1(config-if)#   lacp key 401 aggregation enable
5520-24T-FabricEngine:1(config-if)#   lacp enable
5520-24T-FabricEngine:1(config-if)#   exit
5520-24T-FabricEngine:1(config)#
   ```

Optional: a second fresh node with `paste-test-lab-b.cfg`, for the SMLT peer
side.

### A4. What `q` does at a prompt
Unblocks: review finding 7 (the tool sends `q` + Enter after a timeout, which
lands at the prompt when no pager was stuck).

On any FE node: at the privileged prompt (`#`) type `q` and Enter. Log in again
if needed, then the same at the user prompt (`>`). Say whether the session
stayed open.

Output:

```text
5520-24T-FabricEngine:1#
5520-24T-FabricEngine:1#q
q
                         ^
% Invalid input detected at '^' marker.
5520-24T-FabricEngine:1#
# but on that front: I've seen switches that start configuring an oob interface in that case. This 5520s don't in this OS version.
```

### A5. Long names and long port lists in the 9.x tables
Unblocks: confirms the overflow fix from the last round, which is built on what
8.x does.

On **fe-01** (ports 1/10-1/15 are uncabled, which is fine):

```
vlan create 77 name "dc1-servers-production-backend-vlan-xxxx" type port-mstprstp 0
vlan i-sid 77 20077
sys name gx-11-s72-p1-core-distribution-01
interface gigabitEthernet 1/10-1/15
flex-uni enable
exit
i-sid 30100 elan
c-vid 102 port 1/10,1/11,1/12,1/13,1/14,1/15
exit
```

Then on **fe-01**:

```
show vlan i-sid
show i-sid
show isis spbm i-sid all
```

Output (fe-01):

```text
fe-01:1(config)#$e 77 name "dc1-servers-production-backend-vlan-xxxx" type port-mstprstp 0        
fe-01:1(config)#vlan i-sid 77 20077
fe-01:1(config)#sys name gx-11-s72-p1-core-distribution-01
gx-11-s72-p1-core-distribution-01:1(config)#interface gigabitEthernet 1/10-1/15
gx-11-s72-p1-core-distribution-01:1(config-if)#flex-uni enable

 Warning: Auto-Sense will be disabled before enabling FLEX-UNI on port. 

 Warning: Auto-Sense will be disabled before enabling FLEX-UNI on port. 

 Warning: Auto-Sense will be disabled before enabling FLEX-UNI on port. 

 Warning: Auto-Sense will be disabled before enabling FLEX-UNI on port. 

 Warning: Auto-Sense will be disabled before enabling FLEX-UNI on port. 

 Warning: Auto-Sense will be disabled before enabling FLEX-UNI on port. 
gx-11-s72-p1-core-distribution-01:1(config-if)#exit
gx-11-s72-p1-core-distribution-01:1(config)#i-sid 30100 elan
gx-11-s72-p1-core-distribution-01:1(elan:30100)#c-vid 102 port 1/10,1/11,1/12,1/13,1/14,1/15
gx-11-s72-p1-core-distribution-01:1(elan:30100)#exit
gx-11-s72-p1-core-distribution-01:1(config)#
gx-11-s72-p1-core-distribution-01:1(config)#show vlan i-sid
************************************************************************************
                Command Execution Time: Sat Nov 28 14:49:33 2026 UTC
************************************************************************************

====================================================================================================
                                   Vlan I-SID
====================================================================================================
VLAN_ID    I-SID                VLAN NAME                        I-SID NAME                      
-----------------------------------------------------------------------------------------------------------
1                              
40         20040                servers                          ISID-20040                      
77         20077                dc1-servers-production-backend-~ ISID-20077                      
4048       15999999             onboarding-vlan                  Onboarding I-SID                
4051                           
4052                           

6 out of 6 Total Num of Vlans displayed

gx-11-s72-p1-core-distribution-01:1(config)#show i-sid
************************************************************************************
                Command Execution Time: Sat Nov 28 14:49:33 2026 UTC
************************************************************************************

==================================================================================================================================
                                                            Isid Info
==================================================================================================================================
ISID      ISID              PORT               MLT                ORIGIN                      ISID                            
ID        TYPE     VLANID   INTERFACES         INTERFACES                                     NAME                            
----------------------------------------------------------------------------------------------------------------------------------
20040     CVLAN    40       1/4                -                  C  ---  -  ---  -  -  --    ISID-20040                      
20077     CVLAN    77       -                  -                  C  ---  -  ---  -  -  --    ISID-20077                      
30100     ELAN     N/A      c102:1/10-1/15     -                  C  ---  -  ---  -  -  --    ISID-30100                      
15999999  CVLAN    4048     -                  -                  C  ---  -  ---  -  -  --    Onboarding I-SID                
16777001  ELAN     N/A      -                  -                  C  ---  -  ---  -  -  --    FAN-ISID                        

c: customer vid    u: untagged-traffic

All 5 out of 5 Total Num of i-sids displayed

ORIGIN Legend:
C: manually configured; D: discovered by FA or EPT; M: FA management; E: discovered by EAP
A: auto-sense; R: multi-area redist; RV: radius created vlan; S: static routed multicast
l: discover by local switch  r: discover by remote VIST switch
gx-11-s72-p1-core-distribution-01:1(config)#show isis spbm i-sid all
************************************************************************************
                Command Execution Time: Sat Nov 28 14:49:34 2026 UTC
************************************************************************************

==========================================================================================================================================================================
                                                                              SPBM ISID INFO
==========================================================================================================================================================================
ISID      SOURCE NAME    VLAN   SYSID                TYPE         HOST_NAME                      ISID NAME                        AREA       AREA NAME
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------
15999999  0.00.12        4051   0c8b.dbdf.0084       discover     fe-02                          Onboarding I-SID                 HOME                      
20040     0.00.12        4052   0c8b.dbdf.0084       discover     fe-02                          ISID-20040                       HOME                      
15999999  0.00.14        4051   0cd7.2510.0084       discover     fe-04                          Onboarding I-SID                 HOME                      
20010     0.00.14        4052   0cd7.2510.0084       discover     fe-04                          ISID-20010                       HOME                      
20020     0.00.14        4052   0cd7.2510.0084       discover     fe-04                          ISID-20020                       HOME                      
20030     0.00.14        4052   0cd7.2510.0084       discover     fe-04                          ISID-20030                       HOME                      
30100     0.00.14        4052   0cd7.2510.0084       discover     fe-04                          ISID-30100                       HOME                      
15999999  0.00.13        4051   0cec.14b2.0084       discover     fe-03                          Onboarding I-SID                 HOME                      
20010     0.00.13        4052   0cec.14b2.0084       discover     fe-03                          ISID-20010                       HOME                      
20020     0.00.13        4052   0cec.14b2.0084       discover     fe-03                          ISID-20020                       HOME                      
20030     0.00.13        4052   0cec.14b2.0084       discover     fe-03                          ISID-20030                       HOME                      
30100     0.00.13        4052   0cec.14b2.0084       discover     fe-03                          ISID-30100                       HOME                      
15999999  0.00.11        4051   0cf1.32f1.0084       config       gx-11-s72-p1-core-distribution-01 Onboarding I-SID                 HOME                      
20040     0.00.11        4052   0cf1.32f1.0084       config       gx-11-s72-p1-core-distribution-01 ISID-20040                       HOME                      
30100     0.00.11        4052   0cf1.32f1.0084       config       gx-11-s72-p1-core-distribution-01 ISID-30100                       HOME                      

--------------------------------------------------------------------------------------------------------------------------------------------------------------------------
Home:   Total number of SPBM ISID entries configured: 3
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------
Home:   Total number of SPBM ISID entries discovered: 12
Remote: Total number of SPBM ISID entries discovered: 0
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------
Home:   Total number of SPBM ISID entries: 15
Remote: Total number of SPBM ISID entries: 0
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------

gx-11-s72-p1-core-distribution-01:1(config)#
```

And on **fe-02** (it shows fe-01's long name in the SPBM table):

```
show isis spbm i-sid all
```

Output (fe-02):

```text
fe-02:1(config)#show isis spbm i-sid all
************************************************************************************
                Command Execution Time: Sat Nov 28 14:50:23 2026 UTC
************************************************************************************

==========================================================================================================================================================================
                                                                              SPBM ISID INFO
==========================================================================================================================================================================
ISID      SOURCE NAME    VLAN   SYSID                TYPE         HOST_NAME                      ISID NAME                        AREA       AREA NAME
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------
15999999  0.00.12        4051   0c8b.dbdf.0084       config       fe-02                          Onboarding I-SID                 HOME                      
20040     0.00.12        4052   0c8b.dbdf.0084       config       fe-02                          ISID-20040                       HOME                      
15999999  0.00.14        4051   0cd7.2510.0084       discover     fe-04                          Onboarding I-SID                 HOME                      
15999999  0.00.13        4051   0cec.14b2.0084       discover     fe-03                          Onboarding I-SID                 HOME                      
15999999  0.00.11        4051   0cf1.32f1.0084       discover     gx-11-s72-p1-core-distribution-01 Onboarding I-SID                 HOME                      
20040     0.00.11        4052   0cf1.32f1.0084       discover     gx-11-s72-p1-core-distribution-01 ISID-20040                       HOME                      

--------------------------------------------------------------------------------------------------------------------------------------------------------------------------
Home:   Total number of SPBM ISID entries configured: 2
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------
Home:   Total number of SPBM ISID entries discovered: 4
Remote: Total number of SPBM ISID entries discovered: 0
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------
Home:   Total number of SPBM ISID entries: 6
Remote: Total number of SPBM ISID entries: 0
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------

fe-02:1(config)#
fe-02:1(config)#
```

Set fe-01's sysname back afterwards.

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
| C4.1 | Does ZTP set `lacp smlt-sys-id` (and the vIST) on new pairs, or is that by hand? | whether the new-switch config must mention it |
| C4.2 | Does your ZTP leave access ports in **auto-sense**, or turn it off? | finding 4 |
| C4.3 | An I-SID the DvR controllers attach to a VLAN that does **not** follow the 250/251/270/271/299 convention: reuse it, or stop and ask? (Today: reused and now marked `[!]`.) | finding 6 |
| C4.4 | ERS servers with LACP: is the **LACP key** = an MLT id on ERS, or free-form? | idea 3 |
| C4.5 | Old-switch snapshots: how many days before the window is the plan made, and is a fresh read on the night allowed? | idea 6 (changes since the plan) |
| C4.6 | Still open from round 2: R6 (downstream switches), R19 (paper or tablet, language), R20 (how many real migrations so far). | prioritising |
