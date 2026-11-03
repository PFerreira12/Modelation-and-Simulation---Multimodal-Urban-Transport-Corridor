"""Bring back highway data that was deleted in JOSM, using the original download.

JOSM empties a deleted way's node list before saving it, and removes deleted
nodes from the ways that survive. So the edited file alone can't rebuild those
roads. This script copies them back from the original .osm:

- every way tagged highway=* : un-deleted, and its original node list put back
  (only when the edited way has no nodes that weren't in the original, so
  geometry you drew yourself is kept)
- every node those ways use, and every node tagged highway=* (crossings, signals)
- turn restrictions, bus routes, route masters and public transport stop areas,
  with their original members (and those members' nodes)

Anything else you deleted (buildings, landuse, cemeteries...) stays deleted.

Usage: python3 restore_highways_from_original.py original.osm edited.osm output.osm
"""
import copy
import sys
import xml.etree.ElementTree as ET

orig_path, edit_path, out_path = sys.argv[1:4]
orig = ET.parse(orig_path).getroot()
tree = ET.parse(edit_path)
edit = tree.getroot()

KINDS = ("node", "way", "relation")
O = {k: {e.get("id"): e for e in orig.findall(k)} for k in KINDS}
E = {k: {e.get("id"): e for e in edit.findall(k)} for k in KINDS}
counts = {"undeleted": 0, "re-added": 0, "nodes put back in ways": 0, "members put back": 0}


def tags(e):
    return {t.get("k"): t.get("v") for t in e.findall("tag")}


def is_subsequence(short, long):
    it = iter(long)
    return all(x in it for x in short)


def revive(kind, oid):
    """Make sure object kind/oid exists and is not deleted in the edited file."""
    src = O[kind].get(oid)
    cur = E[kind].get(oid)
    if cur is None:
        if src is None:
            return None
        cur = copy.deepcopy(src)
        cur.set("action", "modify")
        edit.append(cur)
        E[kind][oid] = cur
        counts["re-added"] += 1
    elif cur.get("action") == "delete":
        if src is not None:
            for child in list(cur):
                cur.remove(child)
            for child in src:
                cur.append(copy.deepcopy(child))
        cur.set("action", "modify")
        counts["undeleted"] += 1
    return cur


def restore_way(oid):
    w = revive("way", oid)
    src = O["way"].get(oid)
    if w is None or src is None:
        return
    orig_refs = [nd.get("ref") for nd in src.findall("nd")]
    cur_refs = [nd.get("ref") for nd in w.findall("nd")]
    # restore when the edited way only lost nodes (closed areas may also be re-rotated)
    if cur_refs != orig_refs and set(cur_refs) <= set(orig_refs):
        for nd in w.findall("nd"):
            w.remove(nd)
        first_tag = next((i for i, c in enumerate(w) if c.tag == "tag"), len(w))
        for i, ref in enumerate(orig_refs):
            w.insert(first_tag + i, ET.Element("nd", ref=ref))
        w.set("action", "modify")
        counts["nodes put back in ways"] += len(orig_refs) - len(cur_refs)
    for ref in orig_refs:
        revive("node", ref)


for oid, w in O["way"].items():
    if "highway" in tags(w):
        restore_way(oid)

for oid, n in O["node"].items():
    if "highway" in tags(n):
        revive("node", oid)


def wanted_relation(t):
    return (t.get("type") in ("restriction", "route_master")
            or (t.get("type") == "route" and t.get("route") in ("bus", "trolleybus"))
            or t.get("public_transport") == "stop_area")


for oid, rel in O["relation"].items():
    if not wanted_relation(tags(rel)):
        continue
    r = revive("relation", oid)
    orig_members = [(m.get("type"), m.get("ref"), m.get("role")) for m in rel.findall("member")]
    cur_members = [(m.get("type"), m.get("ref"), m.get("role")) for m in r.findall("member")]
    if cur_members != orig_members and is_subsequence(cur_members, orig_members):
        for m in r.findall("member"):
            r.remove(m)
        for i, (t, ref, role) in enumerate(orig_members):
            r.insert(i, ET.Element("member", type=t, ref=ref, role=role))
        r.set("action", "modify")
        counts["members put back"] += len(orig_members) - len(cur_members)
    for t, ref, _ in orig_members:
        if t == "way":
            restore_way(ref)
        elif t == "node":
            revive("node", ref)
        # nested relations (e.g. routes inside a route_master) are handled by the loop

# keep the usual OSM order: bounds, nodes, ways, relations
order = {"bounds": 0, "node": 1, "way": 2, "relation": 3}
children = sorted(list(edit), key=lambda c: order.get(c.tag, 4))
for c in list(edit):
    edit.remove(c)
edit.extend(children)

tree.write(out_path, encoding="UTF-8", xml_declaration=True)
for k, v in counts.items():
    print(f"{k}: {v}")
