# Documentation

| File | For whom | What |
|---|---|---|
| [MIGRATION-NIGHT.md](MIGRATION-NIGHT.md) | whoever runs a window | One migration in order, in two phases - what is prep and what is window work - with the command and the menu key for each step, and what to do when a step says no |
| [../README.md](../README.md) | everyone | **Part 1**: what the tool does, how to get it running, what you type day to day |
| [REFERENCE.md](REFERENCE.md) | everyone, once part 1 is not enough | **Part 2**: every section of part 1 in full - every flag, every output, every setting, and the reasoning |
| [DEVELOPMENT.md](DEVELOPMENT.md) | whoever works on the tool | **Part 3**: the gates, the test suite, the fixtures, the project layout, `tools/weft-sweep.py` |
| [REFERENCE.md#what-will-it-put-on-a-switch-explain-config](REFERENCE.md#what-will-it-put-on-a-switch-explain-config) | whoever changes or reviews the generated config | `explain-config`: every line the generator can emit, and the `config.yaml` key for each part |
| [ANONYMIZING.md](ANONYMIZING.md) | whoever sends output out of the building | `anonymize`: what it replaces, what it keeps, how to read its review list, and what it cannot do |
| [CAPTURE-REQUESTS.md](CAPTURE-REQUESTS.md) | whoever can reach a lab or production | The device output the tool still needs, what each piece unblocks, and the results of the lab rounds so far |
| [FOLLOW-UPS.md](FOLLOW-UPS.md) | whoever works on the tool | Open work that is designed but waits on something, and why |
| [IDEAS.md](IDEAS.md) | whoever works on the tool | Things that might be worth building, where nobody has decided whether we want them - with what each would cost and displace |
| [CONNECTIONS.md](CONNECTIONS.md) | whoever debugs a login | The session layer: ERS Ctrl-Y gate, paging, retries, console server |
| [MAC-CHECK.md](MAC-CHECK.md) | whoever reads a MAC check | `migration-check`: commands, verdicts, what it cannot see |
| [decisions/](decisions/) | whoever changes the MAC check | Its decision records |
| [lab/](lab/) | the lab | Generated configs to paste on a lab switch |

Decisions about the repository as a whole are in `../council/DECISIONS.md`.
