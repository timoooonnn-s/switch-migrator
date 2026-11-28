enable
configure terminal
prompt node-b


interface gigabitEthernet 1/1-1/4
no auto-sense enable
exit
no router isis enable
router isis
spbm 1
spbm 1 nick-name 0.00.22
spbm 1 b-vid 4051-4052 primary 4051
manual-area 49.0001


router isis enable
interface gigabitEthernet 1/1
isis
isis spbm 1
isis enable
no shutdown
exit
