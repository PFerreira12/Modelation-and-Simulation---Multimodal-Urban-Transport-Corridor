#!/usr/bin/env bash
# Builds boavista.net.xml from the cleaned OSM (map_clean.osm, copied here as boavista.osm).
# Built without the guessing/cleanup options (junction joining, roundabout guessing, geometry removal,
# edge removal, sidewalk/crossing/walkingarea/bike-lane guessing, TLS guessing/joining): the network
# follows the OSM data as tagged.
# This version also leaves out the Metrobus (highway=busway discarded by boavista_overrides.typ.xml)
# and all sidewalks/walking areas (the osmNetconvertPedestrians typemap is not loaded).
set -e
cd "$(dirname "$0")"
: "${SUMO_HOME:?set SUMO_HOME}"
T="$SUMO_HOME/data/typemap"
netconvert --osm-files boavista.osm -o boavista.net.xml \
  --type-files "$T/osmNetconvert.typ.xml,$T/osmNetconvertUrbanDe.typ.xml,boavista_overrides.typ.xml" \
  --osm.turn-lanes --osm.lane-access --no-turnarounds.except-deadend \
  --ptstop-output stops.add.xml --ptline-output lines.xml \
  --output.street-names --output.original-names

# Second pass: targeted connection fixes found when validating the routes (see NOTES.md).
# --tls.rebuild regenerates the programs of the OSM-tagged signals so the new connections get link indices.
netconvert -s boavista.net.xml -x boavista_fixes.con.xml --tls.rebuild -o boavista.net.xml

# Optional actuated versions of the signal programs (loaded by boavista.sumocfg as tls_actuated.add.xml)
netconvert -s boavista.net.xml --tls.rebuild --tls.default-type actuated --plain-output-prefix /tmp/boavista_act
python3 - <<'PY'
import xml.etree.ElementTree as ET
r = ET.parse('/tmp/boavista_act.tll.xml').getroot()
out = ET.Element('additional')
out.append(ET.Comment(' Actuated (gap-based) versions of the signal programs. Loading this file makes them active. '))
for t in r.findall('tlLogic'):
    t.set('programID', 'actuated'); out.append(t)
ET.indent(out); ET.ElementTree(out).write('tls_actuated.add.xml', encoding='UTF-8', xml_declaration=True)
PY
