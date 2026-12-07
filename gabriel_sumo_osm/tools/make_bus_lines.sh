#!/usr/bin/env bash
# Makes tools/bus_ptlines_raw.rou.xml (run from this folder after build_net.sh).
# 1. lines_daytime.xml = lines.xml without the night lines (1M, 2M, 12M, 13M) and Flixbus 1783.
# 2. ptlines2flows turns the OSM bus routes into flows. The period here is a placeholder:
#    make_routes.py replaces it with the headways in HEADWAY_MIN.
set -e
cd "$(dirname "$0")/.."
: "${SUMO_HOME:?set SUMO_HOME}"
python3 - <<'PY'
import xml.etree.ElementTree as ET
t = ET.parse('lines.xml'); r = t.getroot()
for l in list(r):
    if l.tag == 'ptLine' and l.get('line') in ('1M', '2M', '12M', '13M', '1783'):
        r.remove(l)
t.write('tools/lines_daytime.xml', encoding='UTF-8', xml_declaration=True)
PY
python3 "$SUMO_HOME/tools/ptlines2flows.py" -n boavista.net.xml -l tools/lines_daytime.xml -s stops.add.xml \
  -o tools/bus_ptlines_raw.rou.xml --use-osm-routes --extend-to-fringe \
  -b 0 -e 4500 -p 1200 --random-begin --seed 42 --ignore-errors --min-stops 1
rm -f stopinfos.xml trips.trips.xml trips.trips.xml.errorlog vehroutes.xml
