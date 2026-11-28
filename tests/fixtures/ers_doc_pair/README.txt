DOC-DERIVED FIXTURE - NOT CAPTURED FROM A DEVICE
================================================

Two ERS 5900-style switches forming an IST pair, written to pin how the
aggregation lines of an ERS running-config are read. The show-command shapes
copy tests/fixtures/ers (a real-looking 5952 capture); the aggregation lines
use the syntax Nortel's SMLT guide (NN48500-518 v3.8, ERS 5520) and Extreme KB
000118263 (ERS 4900/5900) document:

  interface mlt 1 / ist enable peer-ip 10.1.2.2 vlan 4000     the IST
  interface mlt 2 / smlt 2                                     an SMLT leg
  interface Ethernet ALL / smlt port 11 33                     an SLT
  lacp key 20 mlt-id 4                                         key 20 -> MLT 4
  lacp key port 5-6 20, lacp mode port 5-6 active,
  lacp aggregation port 5-6 enable                             an LACP bundle

The hard cases on purpose: the IST MLT is named 'core-peer' (no 'ist' in the
name), the SMLT is MLT 2 on ers-a and MLT 3 on ers-b (both `smlt 2`), and key
30 on ers-a ports 7-8 has no MLT bound. Replace with real captures (request B1
in docs/CAPTURE-REQUESTS.md) and keep the tests.
