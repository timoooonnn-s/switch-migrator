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

### Round 2 (2026-11-28) - what it settled

Kept verbatim in `tests/fixtures/voss_94_lab3/round2_transcript.md`, and as
`r2_*` fixtures.

| Request | Result | What changed |
|---|---|---|
| R2-1 flex-UNI MACs | No fabric: 0 IS-IS adjacencies, the ping failed, no MACs. On that node **every port was auto-sense Disable/OFF**, so the fabric could not build itself | Fabric set up by hand: R3-1 |
| R2-2 paste, regenerated file | **Nothing refused**, every line stored - except `mlt 401 encapsulation dot1q`: accepted silently, not stored, on the LACP MLT that has no members without an LACP partner. Untagged + c-vid of two *different* I-SIDs on one port is fine. MLT endpoints (`c-vid … mlt N`) are not in `show interfaces gigabitEthernet i-sid` | LACP MLT with a real partner: R3-2 |
| R2-3 `show vlan basic` | Cuts even shorter: 15 characters + `~` | A cut name is now completed from the running-config, the only place it is whole |

**One question:** the node of R2-2 had auto-sense **on** for every port it did
not touch (like the round-1 node), the node-a of R2-1 had it **off** for all 26.
Did anything happen on R2-1's node-a besides `prompt` and the R2-1 config - a
reboot, a saved config, a different template? R3-0 records it on every new
node, so the next round answers it either way.

**Before each round-3 item:** fresh nodes, nothing assumed. Paste into the empty
`text` blocks, prompts included.

### R3-0. What a fresh node looks like
On **every** new node, right after `enable` and before anything else:

```
show interfaces gigabitEthernet auto-sense
```

Output (each node, labelled):

```text
# node-c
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

5520-24T-FabricEngine:1>1 2026-11-28T15:45:08.467Z 5520-24T-FabricEngine CP1 - 0x000305c2 - 00000000 GlobalRouter SW INFO Password modified for user rwa


5520-24T-FabricEngine:1>1 2026-11-28T15:45:08.477Z 5520-24T-FabricEngine CP1 - 0x000305ca - 00000000 GlobalRouter SW INFO user rwa connected via console port


5520-24T-FabricEngine:1>ena
ena
5520-24T-FabricEngine:1#show interfaces gigabitEthernet auto-sense
show interfaces gigabitEthernet auto-sense
************************************************************************************
                Command Execution Time: Sat Nov 28 15:45:17 2026 UTC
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

--More-- (q = quit)  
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

5520-24T-FabricEngine:1#
5520-24T-FabricEngine:1#

5520-24T-FabricEngine:1#

it looks the same on all the nodes, before they got touched.

show interfaces gigabitEthernet auto-sense 
************************************************************************************
                Command Execution Time: Sat Nov 28 15:46:32 2026 UTC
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

--More-- (q = quit)    
1/13     Enable       DOWN               --               35                 Disable     
1/14     Enable       DOWN               --               35                 Disable     
1/15     Enable       DOWN               --               35                 Disable     
1/16     Enable       DOWN               --               35                 Disable     
1/17     Enable       DOWN               --               35                 Disable     
1/18     Disable      OFF                --               35                 Disable     
1/19     Disable      OFF                --               35                 Disable     
1/20     Disable      OFF                --               35                 Disable     
1/21     Enable       DOWN               --               35                 Disable     
1/22     Enable       DOWN               --               35                 Disable     
1/23     Enable       DOWN               --               35                 Disable     
1/24     Enable       DOWN               --               35                 Disable     
1/25     Enable       DOWN               --               35                 Disable     
1/26     Enable       DOWN               --               35                 Disable     

node-a:1#  
```

### R3-1. Where flex-UNI MACs are learned — **highest priority**
Unblocks: verification and the MAC check on the new switches (idea 1).

Topology - two fresh FE nodes, two VPCS, and two extra links for R3-2:

```
node-a 1/1  <--->  node-b 1/1      (fabric link, set up by hand below)
node-a 1/2  <--->  VPCS-1
node-b 1/2  <--->  VPCS-2
node-a 1/3  <--->  node-b 1/3      (R3-2: LACP)
node-a 1/4  <--->  node-b 1/4      (R3-2: LACP)
```

**1. The fabric**, taken from fe-01's working round-1 config. On **node-a**
(on node-b the same, with `prompt node-b` and nick-name `0.00.22`):

```
enable
configure terminal
prompt node-a
interface gigabitEthernet 1/1-1/4
no auto-sense enable
exit
no router isis enable
router isis
spbm 1
spbm 1 nick-name 0.00.21
spbm 1 b-vid 4051-4052 primary 4051
manual-area 49.0001
exit
router isis enable
interface gigabitEthernet 1/1
isis
isis spbm 1
isis enable
no shutdown
exit
```

If `no router isis enable` asks for a confirmation, answer `y`. If a line is
refused, keep going and paste the log - the refusals are useful.

**2. The service**, on **both** nodes:

```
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

VPCS-1: `ip 10.30.100.11/24` · VPCS-2: `ip 10.30.100.12/24` · then on VPCS-1
`ping 10.30.100.12`. Right after the ping, on **node-a**:

```
show isis adjacencies
show i-sid mac-address-entry
show interfaces gigabitEthernet fdb-entry
show vlan mac-address-entry
show interfaces gigabitEthernet i-sid
```

If the ping fails, paste it anyway, plus `show isis adjacencies` on node-b.

Output (the setup logs, the ping, node-a):

```text
5520-24T-FabricEngine:1#con t
con t
Enter configuration commands, one per line.  End with CNTL/Z.
5520-24T-FabricEngine:1(config)#enable
configure terminal
prompt node-a
interface gigabitEthernet 1/1-1/4
no auto-sense enable
exit
no router isis enable
router isis
spbm 1
spbm 1 nick-name 0.00.21
spbm 1 b-vid 4051-4052 primary 4051
manual-area 49.0001
exit
router isis enable
interface gigabitEthernet 1/1
isis
isis spbm 1
isis enable
no shutdown
exit

enable
5520-24T-FabricEngine:1(config)#configure terminal
Enter configuration commands, one per line.  End with CNTL/Z.
5520-24T-FabricEngine:1(config)#prompt node-a
node-a:1(config)#interface gigabitEthernet 1/1-1/4
node-a:1(config-if)#no auto-sense enable
node-a:1(config-if)#exit
node-a:1(config)#no router isis enable
WARNING:Disable ISIS will cause traffic disruption
Do you want to continue (y/n) ? router isis
node-a:1(config)#spbm 1
                      ^
% Invalid input detected at '^' marker.
node-a:1(config)#spbm 1 nick-name 0.00.21
                      ^
% Invalid input detected at '^' marker.
1 2026-11-28T15:48:58.638Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/1 entered OFF state
1 2026-11-28T15:48:58.652Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/2 entered OFF state
node-a:1(config)#spbm 1 b-vid 4051-4052 primary 4051
                      ^
% Invalid input detected at '^' marker.
node-a:1(config)#manual-area 49.0001
                       ^
% Invalid input detected at '^' marker.
node-a:1(config)#exit
node-a:1#router isis enable
          ^
% Invalid input detected at '^' marker.
node-a:1#interface gigabitEthernet 1/1
          ^
% Invalid input detected at '^' marker.
1 2026-11-28T15:48:58.669Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/3 entered OFF state
1 2026-11-28T15:48:58.670Z node-a CP1 - 0x000145e5 - 00500001 DYNAMIC SET GlobalRouter BRIDGE INFO New MSTP CIST Root 0x0c60f32c0000 for instance 0
1 2026-11-28T15:48:58.676Z node-a CP1 - 0x0000472e - 00000000 GlobalRouter SNMP WARNING SPBM ISIS node 0c63.ca7a.0084.00 (node-a) l1-metric 666 found mismatch l1-metric on interface Mlt512  with node 0c60.f32c.0084.00 (5520-24T-FabricEngine) l1-metric 2000. Higher l1-metric will take effect for this link.
1 2026-11-28T15:48:58.678Z node-a CP1 - 0x00064708 - 01900005 DYNAMIC SET GlobalRouter MLT WARNING MLT 512 is OPERATIONAL DOWN
1 2026-11-28T15:48:58.684Z node-a CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/4 entered OFF state
1 2026-11-28T15:48:58.686Z node-a CP1 - 0x00004726 - 00000000 GlobalRouter SNMP INFO SPBM detected adj DOWN on Mlt512 , neighbor 0c60.f32c.0084 (5520-24T-FabricEngine)
node-a:1#isis
             ^
% Incomplete command.  See '^' marker.
node-a:1#isis spbm 1
              ^
% Invalid input detected at '^' marker.
node-a:1#isis enable
              ^
% Invalid input detected at '^' marker.
node-a:1#no shutdown
         ^
% Invalid input detected at '^' marker.
node-a:1#exit
1 2026-11-28T15:49:00.218Z node-a CP1 - 0x00030637 - 00000000 GlobalRouter SW INFO user rwa logged out from console port

Using security software from DigiCert. Please visit https://www.digicert.com/iot/trustcore-sdk for more information

Copyright(c) 2010-2026 Extreme Networks.
All Rights Reserved.
5520
Extreme Networks Fabric Engine Build 9.4.0.0
General Availability Released Software, For use in Virtualized Lab environment only

This product is protected by one or more US patents listed at http://www.extremenetworks.com/patents along with their foreign counterparts.

EXTREME NETWORKS Fabric Engine COMMAND LINE INTERFACE


Login: 

Login: 


Login: 

Login: 
Login: 

Login: rwa
rrwa
Password: wa
***

node-a:1>1 2026-11-28T15:49:04.543Z node-a CP1 - 0x000145e5 - 00500001 DYNAMIC SET GlobalRouter BRIDGE INFO New MSTP CIST Root 0x0c63ca7a0000 for instance 0


1 2026-11-28T15:49:04.838Z node-a CP1 - 0x000305ca - 00000000 GlobalRouter SW INFO user rwa connected via console port
node-a:1>

node-a:1>

node-a:1>

node-a:1>

node-a:1>

node-a:1>ena
ena
cnode-a:1#^R
con t
con t
Enter configuration commands, one per line.  End with CNTL/Z.
node-a:1(config)#

node-a:1(config)#

node-a:1(config)#


node-a:1(config)#

node-a:1(config)#

node-a:1(config)#
node-a:1(config)#
enable
configure terminal
prompt node-a
interface gigabitEthernet 1/1-1/4
no auto-sense enable
exit
no router isis enable
router isis
spbm 1
spbm 1 nick-name 0.00.21
spbm 1 b-vid 4051-4052 primary 4051
manual-area 49.0001
exit
router isis enable
interface gigabitEthernet 1/1
isis
isis spbm 1
isis enable
no shutdown
exit

node-a:1(config)#enable
node-a:1(config)#configure terminal
Enter configuration commands, one per line.  End with CNTL/Z.
node-a:1(config)#prompt node-a
node-a:1(config)#interface gigabitEthernet 1/1-1/4
node-a:1(config-if)#no auto-sense enable
node-a:1(config-if)#exit
node-a:1(config)#no router isis enable
WARNING:Disable ISIS will cause traffic disruption
Do you want to continue (y/n) ? router isis
node-a:1(config)#spbm 1
                      ^
% Invalid input detected at '^' marker.
node-a:1(config)#spbm 1 nick-name 0.00.21
                      ^
% Invalid input detected at '^' marker.
node-a:1(config)#spbm 1 b-vid 4051-4052 primary 4051
                      ^
% Invalid input detected at '^' marker.
node-a:1(config)#manual-area 49.0001
                       ^
% Invalid input detected at '^' marker.
node-a:1(config)#exit
node-a:1#router isis enable
          ^
% Invalid input detected at '^' marker.
node-a:1#interface gigabitEthernet 1/1
          ^
% Invalid input detected at '^' marker.
node-a:1#isis
             ^
% Incomplete command.  See '^' marker.
node-a:1#isis spbm 1
              ^
% Invalid input detected at '^' marker.
node-a:1#isis enable
              ^
% Invalid input detected at '^' marker.
node-a:1#no shutdown
         ^
% Invalid input detected at '^' marker.
node-a:1#exit
1 2026-11-28T15:49:17.828Z node-a CP1 - 0x00030637 - 00000000 GlobalRouter SW INFO user rwa logged out from console port

Using security software from DigiCert. Please visit https://www.digicert.com/iot/trustcore-sdk for more information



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

5520-24T-FabricEngine:1>1 2026-11-28T15:50:43.685Z 5520-24T-FabricEngine CP1 - 0x000305c2 - 00000000 GlobalRouter SW INFO Password modified for user rwa
1 2026-11-28T15:50:43.693Z 5520-24T-FabricEngine CP1 - 0x000305ca - 00000000 GlobalRouter SW INFO user rwa connected via console port


5520-24T-FabricEngine:1>ena
ena
5520-24T-FabricEngine:1#con t
con t
Enter configuration commands, one per line.  End with CNTL/Z.
5520-24T-FabricEngine:1(config)#


5520-24T-FabricEngine:1(config)#
5520-24T-FabricEngine:1(config)#

5520-24T-FabricEngine:1(config)#

5520-24T-FabricEngine:1(config)#

5520-24T-FabricEngine:1(config)#

5520-24T-FabricEngine:1(config)#enable
configure terminal
prompt node-benable

5520-24T-FabricEngine:1(config)#configure terminal
Enter configuration commands, one per line.  End with CNTL/Z.
5520-24T-FabricEngine:1(config)#prompt node-b
node-b:1(config)#

node-b:1(config)#
interface gigabitEthernet 1/1-1/4
no auto-sense enable
exit
node-b:1(config)#interface gigabitEthernet 1/1-1/4
node-b:1(config-if)#no auto-sense enable
node-b:1(config-if)#
1 2026-11-28T15:51:26.409Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/1 entered OFF state
1 2026-11-28T15:51:26.416Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/2 entered OFF state
1 2026-11-28T15:51:26.425Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/3 entered OFF state
1 2026-11-28T15:51:26.429Z node-b CP1 - 0x0000c626 - 00000000 GlobalRouter HW INFO Auto-Sense port 1/4 entered OFF state
exit
node-b:1(config)#

node-b:1(config)#no router isis ena
no router isis ena
WARNING:Disable ISIS will cause traffic disruption
Do you want to continue (y/n) ? y
y
node-b:1(config)#1 2026-11-28T15:51:35.183Z node-b CP1 - 0x00374589 - 00000000 GlobalRouter FA INFO Fabric Attach Assignments will be rejected since ISIS is disabled.
1 2026-11-28T15:51:35.207Z node-b CP1 - 0x001dc709 - 00000000 GlobalRouter ISIS INFO ISIS has been brought down by administrator
router isis
router isis
node-b:1(config-isis)#spbm 1
spbm 1
node-b:1(config-isis)#spbm 1 nick-name 0.00.22
spbm 1 nick-name 0.00.22
node-b:1(config-isis)#

node-b:1(config-isis)#1 2026-11-28T15:51:48.612Z node-b CP1 - 0x003dc604 - 00000000 GlobalRouter NICKNAME_SERVER INFO Dynamic nickname client disabled


node-b:1(config-isis)#spbm 1 b-vid 4051-4052 primary 4051
spbm 1 b-vid 4051-4052 primary 4051
node-b:1(config-isis)#manual-area 49.0001
manual-area 49.0001
node-b:1(config-isis)#exi
exi
node-b:1(config)#router isis ena
router isis ena

Error: Vlan does not exist. The SPBM Vlan must exist before assigning to a SPBM instance.

node-b:1(config)#int gi 1/1
int gi 1/1
node-b:1(config-if)#isis
isis
node-b:1(config-if)#isis spbm 1
isis spbm 1
node-b:1(config-if)#isis ena
isis ena
node-b:1(config-if)#no shut
no shut
node-b:1(config-if)#exi
exi
node-b:1(config)#

node-b:1(config)#
node-b:1(config)#
n
ode-b:1(config)#
node-b:1(config)#
node-b:1(config)#
node-b:1(config)#interface gigabitEthernet 1/2
default-vlan-id 0
flex-uni enable
no shutdown
exit
i-sid 30100 elan
untagged-traffic port 1/2
exit
end

interface gigabitEthernet 1/2
node-b:1(config-if)#default-vlan-id 0
node-b:1(config-if)#flex-uni enable
node-b:1(config-if)#no shutdown
node-b:1(config-if)#exit
node-b:1(config)#i-sid 30100 elan
node-b:1(elan:30100)#untagged-traffic port 1/2
node-b:1(elan:30100)#exit
node-b:1(config)#end
node-b:1#
node-b:1#
node-a:1>
node-a:1>ena
ena
node-a:1#con t
con t
Enter configuration commands, one per line.  End with CNTL/Z.
node-a:1(config)#
interface gigabitEthernet 1/2
default-vlan-id 0
flex-uni enable
no shutdown
exit
i-sid 30100 elan
untagged-traffic port 1/2
exit
end

node-a:1(config)#interface gigabitEthernet 1/2
node-a:1(config-if)#default-vlan-id 0
node-a:1(config-if)#flex-uni enable
node-a:1(config-if)#no shutdown
node-a:1(config-if)#exit
node-a:1(config)#i-sid 30100 elan
node-a:1(elan:30100)#untagged-traffic port 1/2
node-a:1(elan:30100)#exit
node-a:1(config)#end
node-a:1#

# didn't actually do the test with the service because there was a fail in the isis config, so it can't fully work anyway. just as a sidenote.
```

### R3-2. An LACP MLT with a real partner
Unblocks: whether the generated LACP MLT gets its members and its tagging
(`mlt N encapsulation dot1q` was silently not stored without members).

Same two nodes. **node-a** gets the MLT the way the generator writes it,
**node-b** is only the LACP partner (no service on it, so nothing loops):

node-a:

```
configure terminal
mlt 403 enable name "f13"
mlt 403 encapsulation dot1q
interface mlt 403
lacp enable key 403
flex-uni enable
exit
interface gigabitEthernet 1/3
lacp key 403 aggregation enable
lacp enable
no shutdown
exit
interface gigabitEthernet 1/4
lacp key 403 aggregation enable
lacp enable
no shutdown
exit
i-sid 30200 elan
c-vid 100 mlt 403
exit
mlt 403 encapsulation dot1q
end
```

(`mlt 403 encapsulation dot1q` twice on purpose: once before the members join,
once after.)

node-b:

```
configure terminal
mlt 403 enable name "partner"
interface mlt 403
lacp enable key 403
exit
interface gigabitEthernet 1/3
lacp key 403 aggregation enable
lacp enable
no shutdown
exit
interface gigabitEthernet 1/4
lacp key 403 aggregation enable
lacp enable
no shutdown
exit
end
```

Wait about 30 seconds, then on **node-a**:

```
show mlt
show lacp interface gigabitEthernet 1/3-1/4
show running-config
show i-sid
```

Output (both config logs and node-a):

```text
node-a:1#
configure terminal
mlt 403 enable name "f13"
mlt 403 encapsulation dot1q
interface mlt 403
lacp enable key 403
flex-uni enable
exit
interface gigabitEthernet 1/3
lacp key 403 aggregation enable
lacp enable
no shutdown
exit
interface gigabitEthernet 1/4
lacp key 403 aggregation enable
lacp enable
no shutdown
exit
i-sid 30200 elan
c-vid 100 mlt 403
exit
mlt 403 encapsulation dot1q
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
node-a:1(config-if)#lacp key 403 aggregation enable
node-a:1(config-if)#lacp enable
node-a:1(config-if)#no shutdown
node-a:1(config-if)#exit
node-a:1(config)#interface gigabitEthernet 1/4
node-a:1(config-if)#lacp key 403 aggregation enable
node-a:1(config-if)#lacp enable
node-a:1(config-if)#no shutdown
node-a:1(config-if)#exit
node-a:1(config)#i-sid 30200 elan
node-a:1(elan:30200)#c-vid 100 mlt 403
node-a:1(elan:30200)#exit
node-a:1(config)#mlt 403 encapsulation dot1q

Error: Operation not allowed

node-a:1(config)#

node-b:1#

node-b:1#configure terminal
mlt 403 enable name "partner"
interface mlt 403
lacp enable key 403
exit
interface gigabitEthernet 1/3
lacp key 403 aggregation enable
lacp enable
no shutdown
exit
interface gigabitEthernet 1/4
lacp key 403 aggregation enable
lacp enable
no shutdown
exit
end
configure terminal
Enter configuration commands, one per line.  End with CNTL/Z.
node-b:1(config)#mlt 403 enable name "partner"
node-b:1(config)#interface mlt 403
node-b:1(config-mlt)#lacp enable key 403
node-b:1(config-mlt)#exit
node-b:1(config)#interface gigabitEthernet 1/3
node-b:1(config-if)#lacp key 403 aggregation enable
node-b:1(config-if)#lacp enable
node-b:1(config-if)#no shutdown
node-b:1(config-if)#exit
node-b:1(config)#interface gigabitEthernet 1/4
node-b:1(config-if)#lacp key 403 aggregation enable
node-b:1(config-if)#lacp enable
node-b:1(config-if)#no shutdown
node-b:1(config-if)#exit
node-b:1(config)#end
node-b:1#  

node-b:1#

node-b:1#


node-a:1(config)#show mlt
show lacp interface gigabitEthernet 1/3-1/4
show running-config
show i-sid
show mlt
************************************************************************************
                Command Execution Time: Sat Nov 28 15:56:42 2026 UTC
************************************************************************************

==========================================================================================================================================================================
                                                                                 Mlt Info
==========================================================================================================================================================================
                                     PORT    MLT   MLT       PORT                                                  VLAN 
MLTID IFINDEX NAME                   TYPE   ADMIN CURRENT   MEMBERS                                   ORIGIN        IDS 
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------
403   6546    f13                   trunk   norm   norm                                               CONFIG       

All 1 out of 1 Total Num of mlt displayed

               DESIGNATED   LACP      LACP
MLTID IFINDEX  PORTS        ADMIN     OPER
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------
403    6546    null         enable    down

All 1 out of 1 Total Num of mlt displayed

                                                                                                                         WHICH PORTS
                             WHERE     LOCAL                                    REMOTE                                   PROGRAMMED

MLTID NAME                  CREATED    PORT MEMBERS                             PORT MEMBERS                             IN DATA PATH
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------
403   f13                   LOCAL                                                                                        NONE          

All 1 out of 1 Total Num of mlt displayed

               ENCAP                          PVLAN        VID
MLTID IFINDEX  DOT1Q     LOSSLESS   PVLAN     TYPE         TYPE         FLEX-UNI
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------
403   6546     enable    disable    -         -            -            enable   

All 1 out of 1 Total Num of mlt displayed


node-a:1(config)#how lacp interface gigabitEthernet 1/3-1/4
                  ^
% Invalid input detected at '^' marker.
node-a:1(config)#show running-config
Preparing to Display Configuration...
************************************************************************************
                Command Execution Time: Sat Nov 28 15:56:42 2026 UTC
************************************************************************************
#
# Sat Nov 28 15:56:42 2026 UTC
# box type             : 5520-24T-FabricEngine
# software version     : 9.4.0.0
# cli mode             : ECLI
#

#Card Info : 

#  Slot 1 : 
#       CardType          : 5520-24T-FabricEngine
#       CardDescription   : 5520-24T-FabricEngine
#       CardSerial#       : SIMCA7A-0000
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

interface GigabitEthernet 1/2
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

--More-- (q = quit)     
 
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

                    

--More-- (q = quit) 
#

--More-- (q = quit) 
# SERVICE PROBE CONFIGURATION

--More-- (q = quit)  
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


                    

--More-- (q = quit) 
#

--More-- (q = quit) 
# RA-GUARD CONFIGURATION

--More-- (q = quit)   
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
no shutdown
exit
interface GigabitEthernet 1/2
default-vlan-id 0

flex-uni enable     

--More-- (q = quit)     
no shutdown
no spanning-tree mstp force-port-state enable
exit
interface GigabitEthernet 1/3
no shutdown
lacp key 403 aggregation enable
lacp enable
exit
interface GigabitEthernet 1/4
no shutdown
lacp key 403 aggregation enable
lacp enable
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

--More-- (q = quit)    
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

--More-- (q = quit)      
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


                    

--More-- (q = quit)      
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

--More-- (q = quit)      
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

--More-- (q = quit)                
 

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



                    
node-a:1(config)#   
node-a:1(config)#    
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
