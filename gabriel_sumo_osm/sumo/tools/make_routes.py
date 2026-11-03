"""Builds boavista.rou.xml: vehicle types, car flows on fixed entry->exit routes, and bus flows.

Approach: Guimaraes-style fixed routes (analysis/netedit-edits-in-the-papers.md, Part B / B2).
EVERY NUMBER BELOW IS AN ASSUMPTION. There are no traffic counts for this network yet.
Replace OD / VTYPES / HEADWAY_MIN with real values when you have them and re-run:

    export SUMO_HOME=...; export PYTHONPATH=$SUMO_HOME/tools
    python3 tools/make_routes.py [CAR_SCALE]     (run from the sumo/no_metrobus_no_sidewalks_2026-10-24/ folder; default 0.6)

CAR_SCALE multiplies the assumed peak car demand in OD. The default 0.6 is the highest level the network carries cleanly
with the OSM signals and default timings (see NOTES.md); raise it once the signals are retimed.

Simulated period: one weekday morning peak, 08:00-09:00, preceded by a 15-min warm-up.
Simulation time 0 = 07:45. Warm-up 0-900 s at WARMUP_FACTOR of peak; peak 900-4500 s.
Exclude 0-900 s from results.
"""
import math
import sys
import xml.etree.ElementTree as ET
import sumolib

NET = "boavista.net.xml"
BUS_RAW = "tools/bus_ptlines_raw.rou.xml"   # ptlines2flows.py output (daytime lines only)
OUT = "boavista.rou.xml"

WARMUP_END = 900
END = 4500
WARMUP_FACTOR = 0.75
# Multiplies every car flow in OD (not the buses). Build demand levels (low / medium / peak /
# over-saturated) by changing this one number: python3 tools/make_routes.py 0.8
CAR_SCALE = float(sys.argv[1]) if len(sys.argv) > 1 else 0.6

# Boundary edges of the built network, found with sumolib (from/to node with no other car edge).
# Edge IDs are only valid for boavista.net.xml as built by build_net.sh.
IN = {
    "BoavistaW":      "1352740784#0",   # Avenida da Boavista, west end
    "BoavistaE":      "13854847#0",     # Avenida da Boavista, east end
    "CincoOutubro":   "741767468#0",    # Rua de Cinco de Outubro (NW arm of the Rotunda)
    "JulioDinis":     "482296560#0",    # Rua de Julio Dinis (SE)
    "NSFatima":       "13715172#0",     # Rua de Nossa Senhora de Fatima (NE)
    "CapHGalvao":     "176070912",      # Rua Capitao Henrique Galvao (N)
    "CampoAlegreW":   "-224648421#5",   # Rua do Campo Alegre, west end
    "BomSucesso":     "36748085#0",     # Rua do Bom Sucesso (S)
    "ViaPanSec":      "482276568",      # Via Panoramica (secondary)
    "ViaPanTer":      "-39911832",      # Via Panoramica (tertiary)
    "BoaViagem":      "-548373865",     # Travessa da Boa Viagem
    "PedroHispano":   "167487356#0",    # Rua de Pedro Hispano
    "BessaLeite":     "1175977170#0",   # Rua de Antonio Bessa Leite
    "Venezuela":      "28394284#0",     # Rua da Venezuela
    "AgramonteA":     "-376599040",     # Rua de Agramonte (interior dead end, side-street source)
}
OUT_E = {
    "BoavistaW":      "1391835488#2",
    "BoavistaE":      "13854848#3",
    "Franca":         "483715766",      # Avenida da Franca (N, exit only)
    "JulioDinis":     "-482296560#0",
    "NSFatima":       "-13715172#0",
    "CapHGalvao":     "-1018656236",
    "CampoAlegreW":   "224648421#5",
    "BomSucesso":     "-36748085#0",
    "EntreCampos":    "128363657",      # Rua de Entre Campos (S)
    "Golgota":        "39911779",       # Rua do Golgota (S)
    "ViaPanTer":      "39911832",
    "BoaViagem":      "548373865",
    "TenValadim":     "30912920",       # Rua do Tenente Valadim
    "Venezuela":      "28394279#1",
    "Agramonte":      "-480743163",
}

# Peak-hour entry volume (veh/h) and destination shares. ASSUMED.
# Main roads sized from lane counts (~600-700 veh/h per urban lane at saturation-limited
# signals); side streets 50-150 veh/h as the analysis recommends.
OD = {
    "BoavistaW":    (1400, {"BoavistaE": .35, "Franca": .20, "JulioDinis": .12, "BomSucesso": .10,
                            "NSFatima": .05, "EntreCampos": .08, "TenValadim": .04, "CapHGalvao": .06}),
    "BoavistaE":    (900,  {"BoavistaW": .55, "Franca": .10, "JulioDinis": .08, "BomSucesso": .10,
                            "CampoAlegreW": .12, "NSFatima": .05}),
    "CincoOutubro": (600,  {"BoavistaW": .30, "BoavistaE": .30, "JulioDinis": .15, "BomSucesso": .15,
                            "Franca": .10}),
    "JulioDinis":   (500,  {"BoavistaW": .40, "Franca": .25, "BoavistaE": .20, "NSFatima": .05,
                            "CampoAlegreW": .10}),
    # Campo Alegre -> Boavista W is left out: the only path is round the Rotunda and back (3.1 km).
    "CampoAlegreW": (700,  {"JulioDinis": .40, "BomSucesso": .20, "BoavistaE": .15,
                            "EntreCampos": .10, "Golgota": .05, "Franca": .10}),
    "BomSucesso":   (300,  {"BoavistaW": .35, "BoavistaE": .25, "Franca": .20, "CampoAlegreW": .20}),
    "ViaPanSec":    (400,  {"CampoAlegreW": .30, "BoavistaW": .25, "BoavistaE": .15, "JulioDinis": .15,
                            "Franca": .15}),
    "ViaPanTer":    (150,  {"CampoAlegreW": .50, "BomSucesso": .50}),
    "NSFatima":     (150,  {"BoavistaW": .50, "JulioDinis": .25, "BomSucesso": .25}),
    "CapHGalvao":   (150,  {"BoavistaW": .40, "BoavistaE": .30, "JulioDinis": .30}),
    "PedroHispano": (150,  {"BoavistaW": .50, "BoavistaE": .50}),
    "BessaLeite":   (150,  {"BoavistaE": .70, "BoavistaW": .30}),
    "Venezuela":    (100,  {"CampoAlegreW": .50, "BoavistaE": .50}),
    "AgramonteA":   (80,   {"BoavistaW": .50, "BoavistaE": .50}),
    "BoaViagem":    (30,   {"CampoAlegreW": 1.0}),
}

# Vehicle mix (ASSUMED, Porto urban). Guimaraes [P4] weights normalised were the reference, but its
# 17% taxis / 9% works vehicles look high for Avenida da Boavista, so they are folded into car/van.
VTYPES = [
    # id, probability, attributes
    ("car",        0.78, dict(vClass="passenger", length="4.5", accel="2.6", decel="4.5", sigma="0.5", maxSpeed="50")),
    ("taxi",       0.04, dict(vClass="taxi", length="4.7", accel="2.6", decel="4.5", sigma="0.5", maxSpeed="50", color="1,0.85,0")),
    ("motorcycle", 0.06, dict(vClass="motorcycle", length="2.2", accel="3.5", decel="6", sigma="0.6", maxSpeed="50")),
    ("van",        0.10, dict(vClass="delivery", length="6.0", accel="2.0", decel="4.0", sigma="0.5", maxSpeed="50")),
    ("truck",      0.02, dict(vClass="truck", length="9.0", accel="1.3", decel="4.0", sigma="0.5", maxSpeed="50")),
]
BUS_TYPE = dict(vClass="bus", length="12", accel="1.2", decel="4.0", sigma="0.2", maxSpeed="50", color="0,0.4,1")


# Peak headways in minutes (ASSUMED, no GTFS used; check against STCP timetables).
HEADWAY_MIN = {"200": 12, "201": 12, "204": 12, "207": 12, "208": 12, "501": 12, "502": 12,
               "202": 15, "203": 15, "209": 15, "402": 15, "403": 15, "503": 15, "504": 15, "507": 15,
               "508": 15, "601": 15, "803": 15, "902": 15, "903": 15, "907": 15,
               "302": 20, "303": 20, "9511": 30, "2046": 30}

# The Metrobus (M1) is not modelled in this version: the busway is discarded when building the net.


def main():
    net = sumolib.net.readNet(NET)
    root = ET.Element("routes")
    root.append(ET.Comment(" Generated by tools/make_routes.py. All flows and headways are ASSUMPTIONS (no counts yet). "
                           "t=0 is 07:45; 0-900 s warm-up at 75%, 900-4500 s = 08:00-09:00 peak. "))

    dist = ET.SubElement(root, "vTypeDistribution", id="mix")
    for vid, p, attrs in VTYPES:
        ET.SubElement(dist, "vType", id=vid, probability=str(p), **attrs)
    ET.SubElement(root, "vType", id="bus", **BUS_TYPE)

    flows, report = [], []
    for o, (total, shares) in OD.items():
        src = net.getEdge(IN[o])
        assert abs(sum(shares.values()) - 1) < 1e-6, o
        for d, s in shares.items():
            dst = net.getEdge(OUT_E[d])
            path, _ = net.getShortestPath(src, dst, vClass="passenger")
            if not path:
                report.append(f"NO PATH {o} -> {d}, dropped")
                continue
            rid = f"{o}_to_{d}"
            ET.SubElement(root, "route", id=rid, edges=" ".join(e.getID() for e in path))
            vph = round(total * s * CAR_SCALE)
            flows.append((rid, vph))
            report.append(f"{rid:32s} {vph:5d} veh/h  {sum(e.getLength() for e in path):6.0f} m")

    # bus routes from ptlines2flows, retimed with the assumed headways
    raw = ET.parse(BUS_RAW).getroot()
    bus_routes = {r.get("id"): r for r in raw.findall("route")}
    bus_flows = []
    for f in raw.findall("flow"):
        line = f.get("line").split(":")[0]
        r = bus_routes[f.get("route")]
        repair(net, r, report)
        root.append(r)
        period = HEADWAY_MIN[line] * 60
        bus_flows.append((f.get("id"), f.get("route"), float(f.get("begin")) % period, period, f.get("line")))

    # flows, sorted by begin as SUMO requires within one file
    items = []
    for rid, vph in flows:
        items.append((0, dict(id=f"{rid}_warmup", type="mix", route=rid, begin="0", end=str(WARMUP_END),
                              vehsPerHour=f"{vph * WARMUP_FACTOR:.0f}", departLane="best", departSpeed="max")))
        items.append((WARMUP_END, dict(id=f"{rid}_peak", type="mix", route=rid, begin=str(WARMUP_END), end=str(END),
                                       vehsPerHour=str(vph), departLane="best", departSpeed="max")))
    for fid, rid, begin, period, line in bus_flows:
        items.append((begin, dict(id=fid, type="bus", route=rid, begin=f"{begin:.0f}", end=str(END),
                                  period=str(period), line=line, departLane="best")))
    for _, attrs in sorted(items, key=lambda x: x[0]):
        ET.SubElement(root, "flow", **attrs)

    ET.indent(root)
    ET.ElementTree(root).write(OUT, encoding="UTF-8", xml_declaration=True)
    car_total = sum(v for _, v in flows)
    bus_ph = sum(3600 / p for *_, p, _ in bus_flows)
    print("\n".join(report))
    print(f"{len(flows)} car routes, {car_total} veh/h peak; {len(bus_flows)} bus flows, {bus_ph:.0f} buses/h")


def repair(net, route, report):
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
            report.append(f"repaired {route.get('id')}: {a.getID()} -> {nxt} via {len(path) - 2} edges")
        else:
            gaps_left = True
            report.append(f"repaired {route.get('id')}: skipped unreachable edge {nxt}")
    route.set("edges", " ".join(fixed))
    # drop stops whose edge is no longer on the route, or out of order
    pos = 0
    for st in list(route.findall("stop")):
        if st.get("busStop") is None:
            # ptlines2flows 'jump' stop over a gap in the OSM route; not needed once the gap is filled
            if "jump" in st.attrib and not gaps_left:
                route.remove(st)
                report.append(f"repaired {route.get('id')}: removed jump stop on {st.get('edge')}")
            continue
        e = STOPS[st.get("busStop")].rsplit("_", 1)[0]
        try:
            pos = fixed.index(e, pos)
        except ValueError:
            route.remove(st)
            report.append(f"repaired {route.get('id')}: dropped stop {st.get('busStop')} not on route")


STOPS = {s.get("id"): s.get("lane") for s in ET.parse("stops.add.xml").getroot().iter("busStop")}

if __name__ == "__main__":
    main()
