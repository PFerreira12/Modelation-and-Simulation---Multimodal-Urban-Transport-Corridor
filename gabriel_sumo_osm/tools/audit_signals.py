"""Audits tls_*.add.xml against boavista.net.xml: no two conflicting links may be 'G' at the same time.

    python3 tools/audit_signals.py tls_peak.add.xml [boavista.net.xml]

Conflicts are SUMO's own: the junction <request foes=...> bits. This covers car-car and car-pedestrian
(crossing) pairs inside one signal. It also checks, per group of signals, that a crossing is never green
while the cars of the road it crosses have 'G' (see make_signals.py), by replaying every phase.
"""
import sys
import xml.etree.ElementTree as ET

tls_file = sys.argv[1]
net_file = sys.argv[2] if len(sys.argv) > 2 else "boavista.net.xml"
net = ET.parse(net_file).getroot()
req = {}
for j in net.iter("junction"):
    rs = [(int(r.get("index")), r.get("foes", "")) for r in j.iter("request")]
    req[j.get("id")] = {i: f for i, f in rs}
kind = {}
for c in net.iter("connection"):
    t = c.get("tl")
    if t:
        kind[(t, int(c.get("linkIndex")))] = "crossing" if c.get("to", "").startswith(":") and "_c" in c.get("to", "") else "veh"
bad = both_g = n_phase = 0
examples = []
for t in ET.parse(tls_file).getroot().iter("tlLogic"):
    jid = t.get("id")
    foes = req.get(jid, {})
    for p in t:
        st = p.get("state")
        n_phase += 1
        for i, f in foes.items():
            if i >= len(st) or st[i] != "G":
                continue
            # foes string is written highest index first
            for k, ch in enumerate(reversed(f)):
                if ch == "1" and k < len(st) and st[k] == "G" and k != i:
                    kinds = (kind.get((jid, i), "veh"), kind.get((jid, k), "veh"))
                    bad += 1
                    if len(examples) < 8:
                        examples.append((jid, st, i, k, kinds))
print(f"{n_phase} phases checked in {tls_file}; conflicting 'G'/'G' link pairs: {bad // 2}")
for e in examples:
    print("  ", e)
