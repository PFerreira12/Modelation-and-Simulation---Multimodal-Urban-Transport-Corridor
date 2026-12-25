# Toy corridor

A small synthetic network used to develop and test the Mesa layer before the real Boavista network is final.
Its values are for development only: they are not calibrated and must never appear in results.

## Layout

- West-east arterial `W - J1 - J2 - J3 - E`, 200 m between nodes, 2 lanes per direction, 13.89 m/s (50 km/h).
- Each of `J1`, `J2`, `J3` is a signalised intersection crossed by a north-south street with 1 lane per direction.
- Signal programs are netconvert's static defaults: 42 s green, 3 s yellow, 2 phases (arterial, cross street), offset 0.
- Bus stops on the right lane: `stop_EB_1` and `stop_EB_2` (eastbound), `stop_WB_1` and `stop_WB_2` (westbound).

## Demand (`toy_<level>.rou.xml`)

The project uses two demand levels, Normal and Peak (no Low; see `config/scenarios.yaml`).

| Level | Arterial, per direction | Each cross street, per direction |
|---|---|---|
| normal | 500 veh/h | 200 veh/h |
| peak | 700 veh/h | 300 veh/h |

Public transport is the same for all levels:

- Line `L1`, vType `bus`, eastbound, every 300 s from t = 30 s.
- Line `M1`, vType `metrobus` (18 m), westbound, every 400 s from t = 60 s.
- Both lines stop for 20 s at each of their 2 stops.

Car flows use `vehsPerHour`, so insertions are evenly spaced and the seed only changes driver behaviour.

## Files

| File | Content |
|---|---|
| `toy.nod.xml`, `toy.edg.xml` | network source |
| `toy.net.xml` | generated network (committed so runs do not need netconvert) |
| `toy.stops.add.xml` | bus stops |
| `toy_normal.rou.xml`, `toy_peak.rou.xml` | vehicle types, bus lines, car flows |
| `toy.sumocfg` | default configuration (normal demand, 0-1800 s, step 0.5 s, seed 1) |

## Rebuild the network

Run from this folder with the `ms-corridor` environment active:

```
netconvert --node-files toy.nod.xml --edge-files toy.edg.xml --output-file toy.net.xml --no-turnarounds true
```

Quick check: `sumo -c toy.sumocfg --route-files toy_peak.rou.xml --duration-log.statistics true`
