"""Writes realistic fixed-time signal plans for every traffic light in boavista.net.xml.

    python3 tools/make_signals.py --period peak      -> tls_peak.add.xml     (cycle 90 s, AM peak routes)
    python3 tools/make_signals.py --period offpeak   -> tls_offpeak.add.xml  (cycle 70 s, off-peak routes)

Every rule and number is explained in REPORT.md (section "Signals", S-1 to S-9). In short:

* In the OSM data each signal is a separate node on one approach (stop line or zebra), so netconvert
  makes ~140 one-phase programs that know nothing about each other. Here the signals are grouped
  into intersections (nodes < CLUSTER_DIST apart) and every member of a group gets a program cut
  from ONE common timeline, so the main road and the side road are never green together.
* Timeline of an intersection (cycle C):
      main green M | 3 s yellow | 2 s all-red | side green S | 3 s yellow | 2 s all-red
  Pedestrians crossing the main road walk during S; pedestrians crossing the side road during M.
* Pedestrian minimum (Decreto-Lei 163/2006, sec. 1.6.4): the pedestrian green must let a person cross
  the carriageway (or up to the central refuge) at 0.4 m/s  ->  W = ceil(width / 0.4).
  Here W includes 3 s of flashing green; a 2 s pedestrian clearance (red for all) follows it.
* A mid-block pedestrian crossing (group with no side road):
      car green | 3 s yellow | 2 s all-red | pedestrian green W | 2 s clearance
* Green split between main and side: Webster (proportional to the critical lane flow ratio q/s,
  s = 1,800 veh/h/lane), then raised to the pedestrian minimum and the 8 s minimum vehicle green.
* The network now has real pedestrian crossing links inside the signal programs (netconvert --crossings.guess).
  A crossing over a road is green ONLY while the cars of that road are red: crossings over Avenida da Boavista
  (or the Rotunda ring) walk during the side-street phase, crossings over side streets during the main phase.
  Cars turning across a green crossing get 'g' (green, yield) instead of 'G', never a protected 'G'.
  Mid-block crossings: cars red during the whole pedestrian window.
* Exit crosswalks without a crossing link (a signal just downstream of a junction, which a stopped car would
  block): green with the main phase and 'o' (drive on with care) during the side phase.
* tools/audit_signals.py checks the result: no two conflicting links (SUMO junction foes) are both 'G'.
* Offsets: a green wave for the AM peak direction (eastbound): each group's main green starts when a
  car leaving the west end at 40 km/h arrives (x / 11.1 m/s, mod C).
"""
import argparse
import math
import itertools
import xml.etree.ElementTree as ET
import sumolib

NET = "boavista.net.xml"
CYCLE = {"peak": 90, "offpeak": 70}
ROUTES = {"peak": "boavista.rou.xml", "offpeak": "boavista_offpeak.rou.xml"}
YELLOW, ALLRED = 3, 2
PED_SPEED = 0.4          # m/s, DL 163/2006 sec. 1.6.4
PED_FLASH = 3            # s of flashing green inside W (Bidarra 2019, Coimbra case study)
PED_CLEAR = 2            # s all-red after the pedestrian green
MIN_GREEN = 8            # s, Porto actuated minimum (Vilarinho et al. 2017)
SAT_FLOW = 1800          # veh/h of green per lane (Vilarinho et al. 2017, straight-ahead)
LANE_UTIL = {1: 1.0, 2: 1.05, 3: 1.10}   # busiest-lane factor (HCM 2010 lane utilisation 0.952 / 0.908)
PROG_SPEED = 40 / 3.6    # m/s, progression speed of the green wave (0.8 x 50 km/h, as tlsCoordinator.py)
CLUSTER_DIST = 45        # m
MAIN_NAMES = {"Avenida da Boavista"}
RING = "Praça de Mouzinho de Alburquerque"
ROLE_OVERRIDE = {"12106041017": "exit"}  # leaves the Rotunda towards Rua de Nossa Senhora de Fátima


def read_links(netfile):
    """tls id -> list of (linkIndex, kind, crossed_edge_ids). kind is 'veh' or 'crossing'."""
    r = ET.parse(netfile).getroot()
    cross_edges = {e.get("id"): e.get("crossingEdges", "").split() for e in r.iter("edge") if e.get("function") == "crossing"}
    out = {}
    for c in r.iter("connection"):
        t = c.get("tl")
        if not t:
            continue
        to = c.get("to")
        if to in cross_edges:
            out.setdefault(t, []).append((int(c.get("linkIndex")), "crossing", cross_edges[to]))
        elif c.get("from").startswith(":") and "_c" in c.get("from"):
            continue  # crossing -> walkingarea, not signalled
        else:
            out.setdefault(t, []).append((int(c.get("linkIndex")), "veh", []))
    return out


def is_junction(node):
    nb = {e.getFromNode() for e in node.getIncoming() if e.allows("passenger")}
    nb |= {e.getToNode() for e in node.getOutgoing() if e.allows("passenger")}
    return len(nb) > 2


def dist_to_junction(edge, downstream, limit=80):
    """Distance from the signal node to the nearest junction, following the road down- or upstream."""
    d, e = 0.0, edge
    node = e.getToNode()
    if not downstream:
        d, node = e.getLength(), e.getFromNode()
    while d < limit:
        if is_junction(node):
            return d
        nxt = [x for x in (node.getOutgoing() if downstream else node.getIncoming())
               if x.allows("passenger") and x.getName() == edge.getName()]
        if not nxt:
            return limit
        e = nxt[0]
        node = e.getToNode() if downstream else e.getFromNode()
        d += e.getLength()
    return limit


def nveh(edge):
    """Lanes cars may use (the sidewalk lane does not count)."""
    return sum(1 for l in edge.getLanes() if l.allows("passenger"))


def carriageway_width(edges):
    """Width of the lanes vehicles use (cars and bus lanes) that a pedestrian has to cross."""
    return sum(l.getWidth() for x in edges for l in x.getLanes() if l.allows("passenger") or l.allows("bus"))


def groups(net, links):
    T = []
    for t in net.getTrafficLights():
        if t.getID() not in links:
            continue
        L = sorted(links[t.getID()])
        inc = sorted({c[0].getEdge() for c in t.getConnections()
                      if c[0].getEdge().getFunction() == "" and (c[0].getEdge().allows("passenger") or c[0].getEdge().allows("bus"))}, key=lambda e: e.getID())
        if not inc:
            continue
        T.append(dict(tls=t, id=t.getID(), edges=inc, xy=inc[0].getToNode().getCoord(),
                      links=L, nlinks=len(L)))
    par = list(range(len(T)))

    def f(i):
        while par[i] != i:
            i = par[i]
        return i
    for i, j in itertools.combinations(range(len(T)), 2):
        if math.dist(T[i]["xy"], T[j]["xy"]) < CLUSTER_DIST:
            par[f(i)] = f(j)
    cl = {}
    for i in range(len(T)):
        cl.setdefault(f(i), []).append(T[i])
    out = []
    for members in cl.values():
        names = {e.getName() for m in members for e in m["edges"]}
        rot = RING in names
        for m in members:
            e = m["edges"][0]
            m["approach"] = dist_to_junction(e, True) <= dist_to_junction(e, False)
            m["width"] = carriageway_width(m["edges"])
            m["W"] = math.ceil(m["width"] / PED_SPEED)
            # crossing links of this signal: which road do they cross, and how wide is it
            m["xings"] = []
            for idx, kind, crossed in m["links"]:
                if kind != "crossing":
                    continue
                ce = [net.getEdge(i) for i in crossed if net.hasEdge(i)]
                names = {x.getName() for x in ce}
                over_main = bool(names & (MAIN_NAMES | {RING}))
                m["xings"].append(dict(idx=idx, over_main=over_main, W=math.ceil(carriageway_width(ce) / PED_SPEED)))
            mainlike = (e.getName() == RING) if rot else (e.getName() in MAIN_NAMES)
            if not m["approach"]:
                m["role"] = "exit"
            else:
                m["role"] = "main" if mainlike else "side"
            m["role"] = ROLE_OVERRIDE.get(m["id"], m["role"])
        g = dict(members=members, rotunda=rot,
                 x=sum(m["xy"][0] for m in members) / len(members),
                 y=sum(m["xy"][1] for m in members) / len(members))
        has_main = any(m["role"] == "main" for m in members)
        has_side = any(m["role"] == "side" for m in members)
        g["kind"] = "intersection" if (has_main and has_side) else "crossing"
        if g["kind"] == "crossing":
            for m in members:
                m["role"] = "main"
        g["names"] = sorted(n for n in names if n)
        out.append(g)
    out.sort(key=lambda g: g["x"])
    return out


def edge_flows(route_file):
    """veh/h on each edge in the analysis hour (car and bus flows)."""
    r = ET.parse(route_file).getroot()
    routes = {x.get("id"): x.get("edges").split() for x in r.iter("route")}
    q = {}
    for f in r.iter("flow"):
        if f.get("begin") == "0" and "_warmup" in f.get("id"):
            continue
        vph = float(f.get("probability")) * 3600 if f.get("probability") else 3600 / float(f.get("period"))
        for e in routes[f.get("route")]:
            q[e] = q.get(e, 0) + vph
    return q


def plan(g, C, q):
    ms = [m for m in g["members"]]
    lane = lambda e: max(1, nveh(e))
    if g["kind"] == "crossing":
        W = max([x["W"] for m in ms for x in m["xings"]] + [m["W"] for m in ms if not m["xings"]])
        M = C - YELLOW - ALLRED - W - PED_CLEAR
        g.update(M=M, S=None, W=W)
        ylane = max((q.get(e.getID(), 0) / lane(e) for m in ms for e in m["edges"]), default=0) / SAT_FLOW
        g["x_sat"] = ylane * C / M if M > 0 else 9
        return
    lost = 2 * (YELLOW + ALLRED)
    avail = C - lost

    def ycrit(role):
        return max((q.get(e.getID(), 0) / lane(e) * LANE_UTIL.get(lane(e), 1.1)
                    for m in ms if m["role"] == role for e in m["edges"]),
                   default=0) / SAT_FLOW
    ym, ys = ycrit("main"), ycrit("side")
    S = avail * ys / (ym + ys) if ym + ys > 0 else avail / 2
    # pedestrian minimum: crossings over the main road walk in S, crossings over side streets in M
    Wmain = max([x["W"] for m in ms for x in m["xings"] if x["over_main"]] +
                [m["W"] for m in ms if m["role"] in ("main", "exit") and not m["xings"]] + [0])
    Wside = max([x["W"] for m in ms for x in m["xings"] if not x["over_main"]] +
                [m["W"] for m in ms if m["role"] == "side" and not m["xings"]] + [0])
    S = max(S, MIN_GREEN, Wmain + PED_CLEAR - ALLRED)   # peds cross the main road during S (+ clearance)
    M = avail - S
    if M < max(MIN_GREEN, Wside):
        M = max(MIN_GREEN, Wside)
        S = avail - M
    S, M = round(S), avail - round(S)
    g.update(M=M, S=S, W=Wmain, ym=ym, ys=ys, x_main=ym * C / M, x_side=ys * C / S if S else 0)


def segments(g):
    """[(name, duration)] of the group's timeline."""
    M, S = g["M"], g["S"]
    if g["kind"] == "crossing":
        return [("car", M), ("car_y", YELLOW), ("allred", ALLRED), ("ped", g["W"]), ("ped_clear", PED_CLEAR)]
    return [("main", M), ("main_y", YELLOW), ("allred1", ALLRED), ("side", S), ("side_y", YELLOW), ("allred2", ALLRED)]


def link_char(m, kind, xing, seg, g):
    """State character of one link of member m in timeline segment seg."""
    if g["kind"] == "crossing":
        if kind == "crossing":
            return "G" if seg == "ped" else "r"
        return {"car": "G", "car_y": "y"}.get(seg, "r")
    if kind == "crossing":
        ped_seg = "side" if xing["over_main"] else "main"      # walk while the cars of that road are red
        return "G" if seg == ped_seg else "r"
    role = m["role"]
    if role == "main":
        return {"main": "G", "main_y": "y"}.get(seg, "r")
    if role == "side":
        return {"side": "G", "side_y": "y"}.get(seg, "r")
    # exit signal (just downstream of the junction)
    if m["xings"]:
        walking = {("side" if x["over_main"] else "main") for x in m["xings"]}
        if seg in walking:
            return "g"                      # turning cars must yield to the walkers
        return "G" if seg in ("main", "main_y", "allred1") else "g"
    return "G" if seg in ("main", "main_y", "allred1") else "o"


def phases(m, g):
    xmap = {x["idx"]: x for x in m["xings"]}
    out = []
    for seg, d in segments(g):
        st = "".join(link_char(m, kind, xmap.get(idx), seg, g) for idx, kind, _ in m["links"])
        out.append((d, st))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--period", choices=["peak", "offpeak"], default="peak")
    ap.add_argument("--no-offsets", action="store_true", help="all offsets 0 (for the sensitivity test)")
    ap.add_argument("--cycle", type=int, default=None)
    ap.add_argument("--ped-speed", type=float, default=None, help="sensitivity test: walking speed (m/s)")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    C = a.cycle or CYCLE[a.period]
    global PED_SPEED
    if a.ped_speed:
        PED_SPEED = a.ped_speed
    out = a.out or f"tls_{a.period}.add.xml"
    net = sumolib.net.readNet(NET, withPrograms=True)
    q = edge_flows(ROUTES[a.period])
    G = groups(net, read_links(NET))
    x0 = min(g["x"] for g in G)
    root = ET.Element("additional")
    root.append(ET.Comment(f" Generated by tools/make_signals.py, period={a.period}, cycle={C} s. See REPORT.md, Signals. "))
    rows = []
    for k, g in enumerate(G):
        plan(g, C, q)
        off = 0 if a.no_offsets else round((g["x"] - x0) / PROG_SPEED) % C
        for m in g["members"]:
            ph = phases(m, g)
            assert sum(d for d, _ in ph) == C, (m["id"], ph)
            assert all(len(st) == m["nlinks"] for _, st in ph)
            # SUMO starts the program (main green) at sim time `offset` (checked with TraCI)
            tl = ET.SubElement(root, "tlLogic", id=m["id"], type="static", programID=f"boavista_{a.period}",
                               offset=str(off))
            for d, s in ph:
                ET.SubElement(tl, "phase", duration=str(d), state=s)
        rows.append((k + 1, g, off))
    ET.indent(root)
    ET.ElementTree(root).write(out, encoding="UTF-8", xml_declaration=True)
    print(f"{out}: {sum(len(g['members']) for g in G)} signals in {len(G)} groups, cycle {C} s")
    for k, g, off in rows:
        roles = {r: sum(1 for m in g["members"] if m["role"] == r) for r in ("main", "side", "exit")}
        if g["kind"] == "crossing":
            print(f"G{k:02d} x={g['x']:6.0f} crossing      car green {g['M']:3d}  ped {g['W']:2d}  offset {off:3d}  "
                  f"x_sat={g['x_sat']:.2f}  {roles}  {', '.join(g['names'])}")
        else:
            print(f"G{k:02d} x={g['x']:6.0f} intersection  main {g['M']:3d}  side {g['S']:3d}  ped(main) {g['W']:2d}  "
                  f"offset {off:3d}  x_main={g['x_main']:.2f} x_side={g['x_side']:.2f}  {roles}  {', '.join(g['names'])}")


if __name__ == "__main__":
    main()
