"""Bring back ONLY the pedestrian crossings (highway=footway + footway=crossing) that the JOSM clean-up removed.
Sidewalks, steps and pedestrian streets are deliberately NOT restored.

JOSM purged them together with the buildings/landuse, so the cleaned map has road geometry only. This script
copies them back from the original download, keeping only the ones that belong to the street network:

  * ways tagged highway=footway|pedestrian|steps (any footway=* value), and
  * every node of such a way lies within MAX_DIST metres of a kept road way (cars, bus, service),
    so park paths, building yards and far-away trails stay out.

Their nodes are copied too. Ways that already exist in the edited file are left alone (an existing deleted
way is brought back). Roads of the map extension (negative ids) are not in the original, so their sidewalks
come from the sidewalk=* tags (netconvert --osm.sidewalks) instead.

Usage: python3 restore_sidewalks_from_original.py original.osm edited.osm output.osm [max_dist_m]
"""
import copy
import math
import sys
import xml.etree.ElementTree as ET

orig_path, edit_path, out_path = sys.argv[1:4]
MAX_DIST = float(sys.argv[4]) if len(sys.argv) > 4 else 30.0
ROAD = {"motorway", "motorway_link", "trunk", "primary", "primary_link", "secondary", "secondary_link", "tertiary",
        "tertiary_link", "residential", "unclassified", "living_street", "service", "busway"}
FOOT = {"footway"}

orig = ET.parse(orig_path).getroot()
tree = ET.parse(edit_path)
edit = tree.getroot()
tg = lambda e: {t.get("k"): t.get("v") for t in e.findall("tag")}
ON = {n.get("id"): n for n in orig.findall("node")}
EN = {n.get("id"): n for n in edit.findall("node")}
EW = {w.get("id"): w for w in edit.findall("way")}


def xy(n):  # metres, local equirectangular around Porto
    return float(n.get("lon")) * 111320 * math.cos(math.radians(41.16)), float(n.get("lat")) * 110540


# road segments of the edited map (kept ways only)
segs = []
for w in edit.findall("way"):
    if w.get("action") == "delete" or tg(w).get("highway") not in ROAD:
        continue
    pts = [xy(EN[r.get("ref")]) for r in w.findall("nd") if r.get("ref") in EN and EN[r.get("ref")].get("action") != "delete"]
    segs += list(zip(pts, pts[1:]))


def dist(p):
    best = 1e9
    for (ax, ay), (bx, by) in segs:
        dx, dy = bx - ax, by - ay
        L = dx * dx + dy * dy
        t = 0 if L == 0 else max(0, min(1, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L))
        best = min(best, math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy))
    return best


import numpy as np
S = np.array([[a[0], a[1], b[0], b[1]] for a, b in segs])


def dist_fast(p):
    ax, ay, bx, by = S[:, 0], S[:, 1], S[:, 2], S[:, 3]
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = np.where(L == 0, 0, np.clip(((p[0] - ax) * dx + (p[1] - ay) * dy) / np.where(L == 0, 1, L), 0, 1))
    return float(np.min(np.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy)))


added = revived = 0
kinds = {}
for w in orig.findall("way"):
    t = tg(w)
    if t.get("highway") not in FOOT or t.get("footway") != "crossing":
        continue
    refs = [r.get("ref") for r in w.findall("nd")]
    if not refs or any(r not in ON for r in refs):
        continue
    wid = w.get("id")
    cur = EW.get(wid)
    if cur is not None and cur.get("action") != "delete":
        continue
    if max(dist_fast(xy(ON[r])) for r in refs) > MAX_DIST:
        continue
    for r in refs:
        if r not in EN:
            nn = copy.deepcopy(ON[r])
            nn.set("action", "modify")
            edit.insert(1, nn)
            EN[r] = nn
        elif EN[r].get("action") == "delete":
            EN[r].attrib.pop("action")
            for c in list(EN[r]):
                EN[r].remove(c)
            for c in ON[r]:
                EN[r].append(copy.deepcopy(c))
            EN[r].set("lat", ON[r].get("lat")); EN[r].set("lon", ON[r].get("lon"))
    if cur is not None:
        for c in list(cur):
            cur.remove(c)
        for c in w:
            cur.append(copy.deepcopy(c))
        cur.set("action", "modify")
        revived += 1
    else:
        nw = copy.deepcopy(w)
        nw.set("action", "modify")
        edit.append(nw)
        added += 1
    k = (t.get("highway"), t.get("footway"))
    kinds[k] = kinds.get(k, 0) + 1

tree.write(out_path, encoding="UTF-8", xml_declaration=True)
print(f"{added} footway ways added, {revived} brought back; by type: {kinds}")
