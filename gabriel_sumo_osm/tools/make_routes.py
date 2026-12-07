"""Builds boavista.rou.xml: vehicle types, car flows on fixed entry->exit routes, and bus flows.

Every number here is explained, with its source, in REPORT.md (section "Demand").

    export SUMO_HOME=...; export PYTHONPATH=$SUMO_HOME/tools
    python3 tools/make_routes.py [--period peak|offpeak] [--scale X] [--out FILE]

    --scale (default DEFAULT_SCALE = 0.6) multiplies the data-derived demand. 1.0 reproduces the volume
    derived from the Câmara do Porto data; the SUMO network (with sidewalks) gridlocks above ~0.5 of it with these signals,
    so the shipped files use 0.45 (REPORT.md D-2 and Q4/Q5). Use --scale 1.0 to test the full data value.

Method (REPORT.md, D-1 to D-6):
  1. Every open end of the network (fringe edge) is an entry and/or exit.
  2. Its weight = lanes x per-lane capacity of its road class (Metro do Porto 2022 demand study, Table 7)
     x a peak utilisation factor per class (assumption).
  3. AM tidal factor: more traffic heads east (towards the Rotunda / city centre) in the AM peak.
  4. Entry->exit shares come from a doubly-constrained gravity model (Furness balancing) over all
     reachable, non-circuitous entry/exit pairs. No distance decay inside the 3 km corridor.
  5. All car flows are scaled so that the two-way flow on Avenida da Boavista at the calibration
     screenline (x = SCREEN_X, between Rua da Argentina and Rua de O Primeiro de Janeiro)
     equals TARGET_SCREEN_VPH (derived from the Câmara do Porto noise plan, see REPORT.md D-2).

Simulated period: t=0 is 07:45. 0-900 s warm-up at WARMUP_FACTOR, 900-4500 s = 08:00-09:00.
"""
import argparse
import math
import xml.etree.ElementTree as ET
import sumolib

NET = "boavista.net.xml"
BUS_RAW = "tools/bus_ptlines_raw.rou.xml"

WARMUP_END = 900
END = 4500
WARMUP_FACTOR = 0.75

# ---- Calibration target (REPORT.md D-2) -------------------------------------------------------
# CMP noise plan 2.0: Av. da Boavista, recent CMP counts, mean daytime hour (07-20 h) = 1,100 veh/h two-way.
# Peak hour = 1,100 x 13 h / 0.78 (share of daily traffic in 07-20 h) / 9.5 (Metro do Porto peak->day factor)
TARGET_SCREEN_VPH = {"peak": 1930, "offpeak": 1100}
DEFAULT_SCALE = 0.40         # shipped level: highest tested level with 0 teleports and 0 queued cars in all 4 seeds on the net with sidewalks (REPORT.md D-2); 0.45 teleports 2 cars in seed 42
SCREEN_X = 1500.0            # net x coordinate of the screenline (m)

# ---- Fringe edges (built net). kind: class key in CAP/UTIL ------------------------------------
#   name: (entry edge or None, exit edge or None, class, side)  side: W = west end, E = east/Rotunda, M = middle
FRINGE = {
    "BoavistaW":       ("-1418#0",       "-1435#2",       "primary",     "W"),
    "Campinas":        ("-1616#0",       None,            "residential", "M"),
    "AlbertoMacedo":   (None,            "-1617#1",       "residential", "M"),
    "JorgeRainel":     (None,            "-1426#3",       "residential", "M"),
    "GomesCosta":      ("-1989",         "-1985#1",       "secondary",   "M"),
    "GomesCostaRes":   (None,            "-1988#1",       "residential", "M"),
    "PinheiroManso":   (None,            "-1613#1",       "residential", "M"),
    "CiriacoCardoso":  ("--1584",        "-1584",         "residential", "M"),
    "BeatoInacio":     ("-1607",         "--1607",        "secondary",   "M"),
    "SaoJoaoBrito":    ("--1772#3",      None,            "secondary",   "M"),  # exit unreachable in the net (turn rules)
    "VCI_W":           ("-1554#0",       "-1578#2",       "motorway_link", "M"),
    "VCI_E":           ("-1530#0",       "-1552#1",       "motorway_link", "M"),
    "DominguezAlvarez": ("-1557#0",      "-4066#1",       "residential", "M"),
    "AzevedoCoutinho": ("--1876#2",      "-1876#2",       "residential", "M"),
    "Argentina":       (None,            "-1542#1",       "residential", "M"),
    "JoaoGrave":       (None,            "-1573#2",       "secondary",   "M"),
    "PrimeiroJaneiro": ("-2182#0",       None,            "residential", "M"),
    "BessaLeite":      ("1175977170#0",  None,            "secondary",   "M"),
    "TenValadim":      (None,            "30912920",      "secondary",   "M"),
    "AntonioCardoso":  (None,            "28394276#1",    "tertiary",    "M"),
    "PedroHispano":    ("167487356#0",   None,            "secondary",   "M"),
    "BelosAres":       ("-1301#0",       None,            "residential", "M"),
    "AntonioJoseCosta": (None,           "-1416",         "residential", "M"),
    "GuerraJunqueiro": ("1016617005#0",  None,            "tertiary",    "M"),
    "JoaoDeDeus":      (None,            "-1259#2",       "residential", "M"),
    "QuinzeNovembro":  (None,            "-1256",         "residential", "M"),
    "Agramonte":       ("-546881508",    "546881508",     "tertiary",    "E"),
    "Meditacao":       (None,            "-950",          "residential", "E"),
    "OfeliaCosta":     (None,            "-1229",         "residential", "E"),
    "CincoOutubro":    ("741767468#0",   None,            "secondary",   "E"),
    "Franca":          ("199488827#0",   "219527968#1",   "secondary",   "E"),
    "BomSucesso":      (None,            "13848825",      "secondary",   "E"),
    "JulioDinis":      ("128245297#0",   "-128245297#0",  "secondary",   "E"),
    "NSFatima":        ("13715172#0",    "-13715172#0",   "tertiary",    "E"),
    "BoavistaE":       ("13854847#0",    "13854848#2",    "primary",     "E"),
}

# Per-lane capacity by road class, veh/h (Metro do Porto 2022 demand study, Table 7:
# "Avenida e Circunvalação" 1,000; "Rua Normal" 750; "Via Rápida" 1,300).
CAP = {"primary": 1000, "secondary": 750, "tertiary": 750, "residential": 750, "motorway_link": 1300}
# Peak-hour utilisation of that capacity at the network edge (ASSUMPTION, REPORT.md D-3).
UTIL = {"primary": 0.55, "motorway_link": 0.45, "secondary": 0.35, "tertiary": 0.25, "residential": 0.08}
# AM tidal factor (ASSUMPTION backed by TomTom/Metro do Porto, REPORT.md D-4): inbound = eastbound.
TIDE = {"peak":    {"W": (1.25, 0.75), "M": (1.0, 1.0), "E": (0.8, 1.2)},     # (production, attraction)
        "offpeak": {"W": (1.0, 1.0),   "M": (1.0, 1.0), "E": (1.0, 1.0)}}
MAX_DETOUR = 1.6     # drop pairs whose route is > 1.6x the straight-line distance + 300 m (loops round the Rotunda)
UTURN_DEG = 135      # drop pairs whose fastest route makes a U-turn (heading change > 135 deg between two edges)
RES_PENALTY = 150    # extra routing cost (m) per residential/service edge, see build_od
MIN_STRAIGHT = 150   # drop pairs whose ends are < 150 m apart (in one side street and out the next one)

# Vehicle types (REPORT.md D-6): only two. A single passenger car (4.5 m long, 1.8 m wide, 2.5 m standing gap,
# the usual SUMO urban car and the average length of a European C-segment car) and the STCP-style 12 m bus.
CAR_TYPE = dict(vClass="passenger", length="4.5", width="1.8", height="1.5", minGap="2.5", accel="2.6", decel="4.5",
                emergencyDecel="9.0", sigma="0.5", maxSpeed="50", color="0.9,0.9,0.9")
BUS_TYPE = dict(vClass="bus", length="12", width="2.55", height="3.2", minGap="3.0", accel="1.2", decel="4.0",
                emergencyDecel="7.0", sigma="0.2", maxSpeed="50", color="0,0.4,1")

# Bus headways in minutes (ASSUMED, as in the 2026-10-24 version; no GTFS used). Off-peak x1.33.
HEADWAY_MIN = {"200": 12, "201": 12, "204": 12, "207": 12, "208": 12, "501": 12, "502": 12,
               "202": 15, "203": 15, "209": 15, "402": 15, "403": 15, "503": 15, "504": 15, "507": 15,
               "508": 15, "601": 15, "803": 15, "902": 15, "903": 15, "907": 15,
               "302": 20, "303": 20, "9511": 30, "2046": 30}


def heading(edge, end):
    shp = edge.getShape()
    (x1, y1), (x2, y2) = (shp[-2], shp[-1]) if end else (shp[0], shp[1])
    return math.degrees(math.atan2(y2 - y1, x2 - x1))


def has_uturn(path):
    for a, b in zip(path, path[1:]):
        d = abs((heading(b, False) - heading(a, True) + 180) % 360 - 180)
        if d > UTURN_DEG:
            return True
    return False


def nveh(edge):
    """Number of lanes cars may use (the sidewalk lane does not count)."""
    return sum(1 for l in edge.getLanes() if l.allows("passenger"))


def screen_edges(net):
    """Avenida da Boavista car edges crossing x = SCREEN_X, split into eastbound and westbound."""
    eb, wb = [], []
    for e in net.getEdges():
        if e.getName() != "Avenida da Boavista" or not e.allows("passenger") or "service" in e.getType():
            continue
        shp = e.getShape()
        for (x1, _), (x2, _) in zip(shp, shp[1:]):
            if min(x1, x2) <= SCREEN_X < max(x1, x2):
                (eb if x2 > x1 else wb).append(e.getID())
                break
    return eb, wb


def build_od(net, period):
    prod, attr, coord = {}, {}, {}
    for name, (ein, eout, cls, side) in FRINGE.items():
        base = CAP[cls] * UTIL[cls]
        pf, af = TIDE[period][side]
        if ein:
            e = net.getEdge(ein)
            prod[name] = base * nveh(e) * pf
            coord[("in", name)] = e.getFromNode().getCoord()
        if eout:
            e = net.getEdge(eout)
            attr[name] = base * nveh(e) * af
            coord[("out", name)] = e.getToNode().getCoord()
    pairs = {}
    # Routing penalty on residential / service edges: the junction clean-up leaves 0.2 m long stubs of side streets
    # beside the Avenida, and a pure length-based route would hop through them (a visible jog) instead of going
    # straight. Every residential edge costs an extra RES_PENALTY m while routing, so a side street is only used
    # when the trip really starts, ends or has to cross there. Lengths are restored right after.
    res = [e for e in net.getEdges() if e.getType().split(".")[-1] in ("residential", "service", "living_street", "unclassified")]
    saved = {e.getID(): e._length for e in res}
    for e in res:
        e._length = e._length + RES_PENALTY
    raw = {}
    for o in prod:
        src = net.getEdge(FRINGE[o][0])
        for d in attr:
            if d == o or (FRINGE[o][2] == FRINGE[d][2] == "motorway_link"):
                continue   # no U-turn back out of the same street; nobody leaves the VCI to rejoin it
            dst = net.getEdge(FRINGE[d][1])
            raw[(o, d)] = net.getFastestPath(src, dst, vClass="passenger")[0]
    for e in res:
        e._length = saved[e.getID()]
    for (o, d), path in raw.items():
        if not path:
            continue
        straight = math.dist(coord[("in", o)], coord[("out", d)])
        length = sum(e.getLength() for e in path)
        if straight < MIN_STRAIGHT or length > MAX_DETOUR * straight + 300 or has_uturn(path):
            continue
        pairs[(o, d)] = path
    # Furness (doubly constrained gravity, deterrence = 1)
    tot_p, tot_a = sum(prod.values()), sum(attr.values())
    attr = {d: a * tot_p / tot_a for d, a in attr.items()}
    T = {k: 1.0 for k in pairs}
    for _ in range(100):
        for o in prod:
            s = sum(v for (oo, _), v in T.items() if oo == o)
            for k in T:
                if k[0] == o and s:
                    T[k] *= prod[o] / s
        for d in attr:
            s = sum(v for (_, dd), v in T.items() if dd == d)
            for k in T:
                if k[1] == d and s:
                    T[k] *= attr[d] / s
    return T, pairs, prod, attr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--period", choices=["peak", "offpeak"], default="peak")
    ap.add_argument("--scale", type=float, default=DEFAULT_SCALE, help="multiplies the data-derived car demand")
    ap.add_argument("--out", default=None)
    ap.add_argument("--no-tide", action="store_true", help="sensitivity test: no AM tidal factor")
    a = ap.parse_args()
    if a.no_tide:
        TIDE["peak"] = TIDE["offpeak"]
    out = a.out or ("boavista.rou.xml" if a.period == "peak" else "boavista_offpeak.rou.xml")
    net = sumolib.net.readNet(NET)
    T, pairs, prod, attr = build_od(net, a.period)

    eb, wb = screen_edges(net)
    # two-way count a screenline counter would see (a route that crosses it twice counts twice)
    through = sum(v * (any(e.getID() in eb for e in pairs[k]) + any(e.getID() in wb for e in pairs[k]))
                  for k, v in T.items())
    k_cal = TARGET_SCREEN_VPH[a.period] / through * a.scale

    root = ET.Element("routes")
    root.append(ET.Comment(f" Generated by tools/make_routes.py, period={a.period}, scale={a.scale}. "
                           "t=0 is 07:45 (peak) ; 0-900 s warm-up, 900-4500 s = analysis hour. See REPORT.md. "))
    ET.SubElement(root, "vType", id="car", **CAR_TYPE)
    ET.SubElement(root, "vType", id="bus", **BUS_TYPE)

    flows, ebf, wbf = [], 0, 0
    for (o, d), v in sorted(T.items()):
        vph = v * k_cal
        if vph < 1:
            continue
        rid = f"{o}_to_{d}"
        edges = [e.getID() for e in pairs[(o, d)]]
        ET.SubElement(root, "route", id=rid, edges=" ".join(edges))
        flows.append((rid, vph))
        ebf += vph * any(e in eb for e in edges)
        wbf += vph * any(e in wb for e in edges)

    raw = ET.parse(BUS_RAW).getroot()
    bus_routes = {r.get("id"): r for r in raw.findall("route")}
    bus_flows = []
    hw_factor = 1.0 if a.period == "peak" else 4 / 3
    for f in raw.findall("flow"):
        line = f.get("line").split(":")[0]
        r = bus_routes[f.get("route")]
        repair(net, r)
        root.append(r)
        period = HEADWAY_MIN[line] * 60 * hw_factor
        bus_flows.append((f.get("id"), f.get("route"), float(f.get("begin")) % period, period, f.get("line")))

    items = []
    for rid, vph in flows:
        items.append((0, dict(id=f"{rid}_warmup", type="car", route=rid, begin="0", end=str(WARMUP_END),
                              probability=f"{vph * WARMUP_FACTOR / 3600:.6f}", departLane="best", departSpeed="max")))
        items.append((WARMUP_END, dict(id=f"{rid}_main", type="car", route=rid, begin=str(WARMUP_END), end=str(END),
                                       probability=f"{vph / 3600:.6f}", departLane="best", departSpeed="max")))
    for fid, rid, begin, period, line in bus_flows:
        items.append((begin, dict(id=fid, type="bus", route=rid, begin=f"{begin:.0f}", end=str(END),
                                  period=f"{period:.0f}", line=line, departLane="best")))
    for _, attrs in sorted(items, key=lambda x: x[0]):
        ET.SubElement(root, "flow", **attrs)
    ET.indent(root)
    ET.ElementTree(root).write(out, encoding="UTF-8", xml_declaration=True)

    tot = sum(v for _, v in flows)
    print(f"{out}: {len(flows)} car routes, {tot:.0f} car veh/h; screenline EB {ebf:.0f} + WB {wbf:.0f} = {ebf + wbf:.0f} veh/h; "
          f"{len(bus_flows)} bus flows, {sum(3600 / p for *_, p, _ in bus_flows):.0f} buses/h")
    print("entries veh/h:", {o: round(sum(v for (oo, _), v in T.items() if oo == o) * k_cal) for o in prod})
    print("exits   veh/h:", {d: round(sum(v for (_, dd), v in T.items() if dd == d) * k_cal) for d in attr})


def repair(net, route):
    """Fill gaps where consecutive edges of an OSM bus route are not connected; drop unreachable stops."""
    edges = route.get("edges").split()
    fixed = [edges[0]]
    gaps_left = False
    for nxt in edges[1:]:
        a, b = net.getEdge(fixed[-1]), net.getEdge(nxt)
        if b in a.getOutgoing():
            fixed.append(nxt)
            continue
        path, _ = net.getShortestPath(a, b, vClass="bus")
        if path:
            fixed.extend(e.getID() for e in path[1:])
        else:
            gaps_left = True
    route.set("edges", " ".join(fixed))
    pos = 0
    for st in list(route.findall("stop")):
        if st.get("busStop") is None:
            if "jump" in st.attrib and not gaps_left:
                route.remove(st)
            continue
        e = STOPS[st.get("busStop")].rsplit("_", 1)[0]
        try:
            pos = fixed.index(e, pos)
        except ValueError:
            route.remove(st)


STOPS = {s.get("id"): s.get("lane") for s in ET.parse("stops.add.xml").getroot().iter("busStop")}

if __name__ == "__main__":
    main()
