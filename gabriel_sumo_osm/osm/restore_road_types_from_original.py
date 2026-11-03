"""Bring back only chosen highway types that were deleted in JOSM, using the original download.

JOSM empties a deleted way's node list before saving it, and removes deleted
nodes from the ways that survive, so the edited file alone can't rebuild a
road. For every way in the original whose highway=* value is in HIGHWAY_TYPES,
this script:

- un-deletes the way (or re-adds it if it was purged)
- puts its original node list back, also undoing nodes you added to it yourself
- un-deletes every node it uses
- removes the nodes you added (negative IDs) once no way uses them any more

Every other deletion (footways, service roads, buildings, relations...) stays as it is.

Usage: python3 restore_road_types_from_original.py original.osm edited.osm output.osm
Other types: add --types primary,secondary,tertiary,residential,primary_link
"""
import argparse
import copy
import xml.etree.ElementTree as ET

HIGHWAY_TYPES = {"primary", "secondary", "tertiary", "residential"}

ap = argparse.ArgumentParser()
ap.add_argument("original")
ap.add_argument("edited")
ap.add_argument("output")
ap.add_argument("--types", help="comma-separated highway values to restore")
args = ap.parse_args()
types = set(args.types.split(",")) if args.types else HIGHWAY_TYPES

orig = ET.parse(args.original).getroot()
tree = ET.parse(args.edited)
edit = tree.getroot()

KINDS = ("node", "way")
O = {k: {e.get("id"): e for e in orig.findall(k)} for k in KINDS}
E = {k: {e.get("id"): e for e in edit.findall(k)} for k in KINDS}
counts = {"ways undeleted": 0, "nodes undeleted": 0, "objects re-added": 0,
          "ways reset to original geometry": 0, "added nodes removed": 0}


def revive(kind, oid):
    """Make sure object kind/oid exists and is not deleted in the edited file."""
    src = O[kind][oid]
    cur = E[kind].get(oid)
    if cur is None:
        cur = copy.deepcopy(src)
        cur.set("action", "modify")
        edit.append(cur)
        E[kind][oid] = cur
        counts["objects re-added"] += 1
    elif cur.get("action") == "delete":
        for child in list(cur):
            cur.remove(child)
        for child in src:
            cur.append(copy.deepcopy(child))
        cur.set("action", "modify")
        counts[f"{kind}s undeleted"] += 1
    return cur


for oid, src in O["way"].items():
    hw = next((t.get("v") for t in src.findall("tag") if t.get("k") == "highway"), None)
    if hw not in types:
        continue
    w = revive("way", oid)
    orig_refs = [nd.get("ref") for nd in src.findall("nd")]
    cur_refs = [nd.get("ref") for nd in w.findall("nd")]
    if cur_refs != orig_refs:
        for nd in w.findall("nd"):
            w.remove(nd)
        first_tag = next((i for i, c in enumerate(w) if c.tag == "tag"), len(w))
        for i, ref in enumerate(orig_refs):
            w.insert(first_tag + i, ET.Element("nd", ref=ref))
        w.set("action", "modify")
        counts["ways reset to original geometry"] += 1
    for ref in orig_refs:
        revive("node", ref)

# drop untagged nodes you added (negative IDs) that no live way uses any more
used = {nd.get("ref") for w in edit.findall("way") if w.get("action") != "delete"
        for nd in w.findall("nd")}
for n in edit.findall("node"):
    if n.get("id").startswith("-") and n.get("id") not in used and n.find("tag") is None:
        edit.remove(n)
        counts["added nodes removed"] += 1

# keep the usual OSM order: bounds, nodes, ways, relations
order = {"bounds": 0, "node": 1, "way": 2, "relation": 3}
children = sorted(list(edit), key=lambda c: order.get(c.tag, 4))
for c in list(edit):
    edit.remove(c)
edit.extend(children)

tree.write(args.output, encoding="UTF-8", xml_declaration=True)
print("restored types:", ", ".join(sorted(types)))
for k, v in counts.items():
    print(f"{k}: {v}")
