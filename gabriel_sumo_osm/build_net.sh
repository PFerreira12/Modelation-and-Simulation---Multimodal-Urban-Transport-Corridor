#!/usr/bin/env bash
# Builds boavista.net.xml from boavista.osm (= osm/08_map_with_sidewalks_restored.osm).
# Differences from the 2026-10-24 "no_metrobus_no_sidewalks" version (REPORT.md N-1 to N-5):
#   * SIDEWALKS ARE BACK: osmNetconvertPedestrians typemap (sidewalk widths), --osm.sidewalks (sidewalk=* tags,
#     and the footway ways restored from the original download), --sidewalks.guess for the roads that have
#     neither (the clean-up purged most sidewalk ways), --walkingareas and --crossings.guess so that every
#     signalised junction gets pedestrian crossing links (needed for the pedestrian signal phases).
#   * --junctions.join (15 m) but ONLY for unsignalised nodes: every OSM signal node is excluded.
#   * yellow 3 s and all-red 2 s in the default programs; the real timings come from tools/make_signals.py.
#   * still no Metrobus (busway discarded by boavista_overrides.typ.xml).
set -e
cd "$(dirname "$0")"
: "${SUMO_HOME:?set SUMO_HOME}"
T="$SUMO_HOME/data/typemap"
SIGNALS=$(python3 - <<'PY'
import xml.etree.ElementTree as ET
r = ET.parse('boavista.osm').getroot()
ids = []
for n in r.iter('node'):
    if n.get('action') == 'delete':
        continue
    t = {x.get('k'): x.get('v') for x in n.findall('tag')}
    if t.get('highway') == 'traffic_signals' or t.get('crossing') == 'traffic_signals':
        ids.append(n.get('id'))
print(','.join(ids))
PY
)
netconvert --osm-files boavista.osm -o boavista.net.xml \
  --type-files "$T/osmNetconvert.typ.xml,$T/osmNetconvertUrbanDe.typ.xml,$T/osmNetconvertPedestrians.typ.xml,boavista_overrides.typ.xml" \
  --osm.turn-lanes --osm.lane-access --osm.sidewalks --no-turnarounds.except-deadend \
  --ptstop-output stops.add.xml --ptline-output lines.xml \
  --output.street-names --output.original-names \
  --junctions.join --junctions.join-dist 15 --junctions.join-exclude "$SIGNALS" \
  --sidewalks.guess --sidewalks.guess.exclude "" --walkingareas --crossings.guess \
  --tls.yellow.time 3 --tls.allred.time 2
