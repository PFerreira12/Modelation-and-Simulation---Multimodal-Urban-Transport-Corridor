"""Bring back turn restrictions and bus routes in a JOSM-edited .osm, using the original download.

When you delete a way in JOSM it is also removed from every relation that used
it, so restrictions and bus routes lose members. This script does not bring
any roads back. It only fixes the relations around the roads you kept:

- turn restrictions: put back with their original members when every member
  (from, via, to) still exists in the edited file. Ones that point at a road
  you removed can't work any more, so they are marked deleted.
- bus routes, route masters and stop areas: put back with their original
  members, in the original order, minus the members you deleted. Members that
  were outside the original download stay as they were (JOSM shows them as
  incomplete, netconvert skips them).
- deleted bus stops (platform nodes) are un-deleted when they sit within
  STOP_RADIUS metres of a road you kept, so netconvert can attach them.

Usage: python3 restore_relations_from_original.py original.osm edited.osm output.osm
"""
import copy
import math
import sys
import xml.etree.ElementTree as ET

STOP_RADIUS = 30  # metres

orig_path, edit_path, out_path = sys.argv[1:4]
orig = ET.parse(orig_path).getroot()
tree = ET.parse(edit_path)
edit = tree.getroot()

KINDS = ("node", "way", "relation")
O = {k: {e.get("id"): e for e in orig.findall(k)} for k in KINDS}
E = {k: {e.get("id"): e for e in edit.findall(k)} for k in KINDS}
counts = {"restrictions restored": 0, "restrictions deleted (road removed)": 0,
          "routes/stop areas restored": 0, "members put back": 0, "bus stops un-deleted": 0}


def tags(e):
    return {t.get("k"): t.get("v") for t in e.findall("tag")}


def live(kind, oid):
    e = E[kind].get(oid)
    return e is not None and e.get("action") != "delete"


def members(rel):
    return [(m.get("type"), m.get("ref"), m.get("role")) for m in rel.findall("member")]


def set_members(rel, mems):
    for m in rel.findall("member"):
        rel.remove(m)
    first_tag = next((i for i, c in enumerate(rel) if c.tag == "tag"), len(rel))
    for i, (t, ref, role) in enumerate(mems):
        rel.insert(first_tag + i, ET.Element("member", type=t, ref=ref, role=role))


def get_relation(oid):
    """The edited relation, re-created or un-deleted from the original if needed."""
    src = O["relation"][oid]
    cur = E["relation"].get(oid)
    if cur is None:
        cur = copy.deepcopy(src)
        edit.append(cur)
        E["relation"][oid] = cur
    elif cur.get("action") == "delete":
        for child in list(cur):
            cur.remove(child)
        for child in src:
            cur.append(copy.deepcopy(child))
    return cur


# --- bus stops next to kept roads -------------------------------------------------
kept_road_nodes = [E["node"][r] for w in edit.findall("way")
                   if w.get("action") != "delete" and "highway" in tags(w)
                   for r in (nd.get("ref") for nd in w.findall("nd")) if live("node", r)]
grid = {}
for n in kept_road_nodes:
    key = (round(float(n.get("lat")), 3), round(float(n.get("lon")), 3))
    grid.setdefault(key, []).append(n)


def near_kept_road(node):
    lat, lon = float(node.get("lat")), float(node.get("lon"))
    for dlat in (-0.001, 0, 0.001):
        for dlon in (-0.001, 0, 0.001):
            for n in grid.get((round(lat + dlat, 3), round(lon + dlon, 3)), []):
                dy = (float(n.get("lat")) - lat) * 111_320
                dx = (float(n.get("lon")) - lon) * 111_320 * math.cos(math.radians(lat))
                if math.hypot(dx, dy) <= STOP_RADIUS:
                    return True
    return False


def wants_pt(t):
    return (t.get("type") == "route_master"
            or (t.get("type") == "route" and t.get("route") in ("bus", "trolleybus"))
            or t.get("public_transport") == "stop_area")


for oid, rel in O["relation"].items():
    if not wants_pt(tags(rel)):
        continue
    for t, ref, role in members(rel):
        if t == "node" and ref in E["node"] and not live("node", ref) \
                and role.startswith(("platform", "stop")) and near_kept_road(E["node"][ref]):
            n = E["node"][ref]
            for child in list(n):
                n.remove(child)
            for child in O["node"][ref]:
                n.append(copy.deepcopy(child))
            n.set("action", "modify")
            counts["bus stops un-deleted"] += 1

# --- turn restrictions ------------------------------------------------------------
for oid, rel in O["relation"].items():
    if tags(rel).get("type") != "restriction":
        continue
    mems = members(rel)
    if any(ref not in O[t] for t, ref, _ in mems):
        continue  # already incomplete in the original download: leave it alone
    cur = E["relation"].get(oid)
    if all(live(t, ref) for t, ref, _ in mems):
        cur = get_relation(oid)
        if members(cur) != mems or cur.get("action") == "delete":
            set_members(cur, mems)
            cur.set("action", "modify")
            counts["restrictions restored"] += 1
    elif cur is not None and cur.get("action") != "delete":
        cur.set("action", "delete")
        counts["restrictions deleted (road removed)"] += 1

# --- bus routes, route masters, stop areas -----------------------------------------
for oid, rel in O["relation"].items():
    if not wants_pt(tags(rel)):
        continue
    keep = [(t, ref, role) for t, ref, role in members(rel)
            if ref not in O[t] or live(t, ref)]
    if not any(ref in O[t] for t, ref, _ in keep):
        continue  # nothing of it left in your area
    cur = get_relation(oid)
    before = members(cur)
    if before != keep or cur.get("action") == "delete":
        set_members(cur, keep)
        cur.set("action", "modify")
        counts["routes/stop areas restored"] += 1
        counts["members put back"] += max(0, len(keep) - len(before))

# keep the usual OSM order: bounds, nodes, ways, relations
order = {"bounds": 0, "node": 1, "way": 2, "relation": 3}
children = sorted(list(edit), key=lambda c: order.get(c.tag, 4))
for c in list(edit):
    edit.remove(c)
edit.extend(children)

tree.write(out_path, encoding="UTF-8", xml_declaration=True)
for k, v in counts.items():
    print(f"{k}: {v}")
