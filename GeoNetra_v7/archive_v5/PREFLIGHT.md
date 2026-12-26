# GeoNetra — pre-demo checklist

Every item has a **pass condition**. A checklist without one is a list of
hopes. If something fails, the fallback is in the right-hand column — decide
it now, not in front of an audience.

Three blocks: **tonight**, **morning of**, **thirty minutes before**.

---

# TONIGHT — about 90 minutes

The point of tonight is to find failures while you can still fix them.

## A. Software, no hardware needed (15 min)

```
[ ] A1  Ground station starts on the Pi
        ssh geonetra@10.89.66.233
        sudo systemctl stop geonetra 2>/dev/null; pkill -f gs_server.py
        cd ~/DEMO/groundstation && python3 gs_server.py

        PASS: prints "[mec] NOT CONFIGURED - set GEONETRA_MEC"
        FAIL: if it prints a MEC url, something exports GEONETRA_MEC.
              Find it:  env | grep GEONETRA   and unset it.
```

```
[ ] A2  Old service cannot come back and steal the ports
        sudo systemctl disable geonetra

        PASS: "Removed ..." or "not found". Either is fine.
        WHY:  if it restarts mid-demo it grabs 8000 and 9000 and the copy
              you are running dies with "address already in use".
```

```
[ ] A3  Dashboard loads from your laptop
        http://10.89.66.233:8000/

        PASS: page renders, banner reads WAITING FOR DRONE, chips grey/red.
        FAIL: laptop is on the wrong network. Check it is on A15.
```

```
[ ] A4  Full dashboard with simulated data
        (second terminal, on the Pi)
        cd ~/DEMO/groundstation && python3 sim_two.py --hazard --nodes 2

        PASS, within 30 s, ALL of:
          - banner reads RAW TELEMETRY
          - 3D map builds a room shape, coloured blue-to-green by height
          - atmosphere shows methane and CO in ppm (after ~15 s preheat)
          - range panel shows two distances with +/- error bars
          - footer shows nearest return, sweep range, packets, battery
        FAIL: stop. Nothing about the hardware will fix a dashboard fault.
              Send me a screenshot tonight.
```

**A4 is the single most valuable test on this list.** It proves the whole
software path with no variables. Do not skip it.

## B. The network (20 min)

```
[ ] B1  Hotspot is on 2.4 GHz and stays there
        Phone -> Mobile Hotspot -> Configure -> Band = 2.4 GHz

        PASS: laptop wifi details report "2.4 GHz (6)" or similar.
        NOTE: do NOT switch it to 5 GHz "just to try". Tomorrow is a
              2.4 GHz demo and the boards are flashed for it.
```

```
[ ] B2  Write down the Pi's address
        ssh geonetra@10.89.66.233 hostname -I

        PASS: an address on 10.89.66.x. WRITE IT ON PAPER.
        WHY:  it has changed twice this week. Paper does not need wifi.
```

```
[ ] B3  Optional but worth it: mDNS from WSL
        sudo apt update && sudo apt install -y libnss-mdns avahi-daemon
        ping -c 2 KIIT-GeoNetra.local

        PASS: replies. Then the IP stops mattering entirely.
```

## C. Firmware — flash all four boards (30 min)

Before flashing each: **Tools -> USB CDC On Boot -> Enabled**.

```
[ ] C1  LiDAR C5    DRONE_ID "lidar"  NET_MODE NET_JOIN
                    JOIN_SSID "A15"   JOIN_PASS <yours>  JOIN_5G_ONLY 0
[ ] C2  Gas C5      DRONE_ID "gas"    NET_MODE NET_JOIN
                    JOIN_SSID "A15"   JOIN_PASS <yours>  JOIN_5G_ONLY 0
[ ] C3  Camera      STA_SSID "A15"    STA_PASS <yours>
[ ] C4  LiDAR S3    AIRCRAFT AC_LIDAR   HAVE_ESCS 0   FLIGHT FC_LISTEN
[ ] C5  Gas S3      AIRCRAFT AC_GAS     HAVE_ESCS 0   FLIGHT FC_NONE
```

```
[ ] C6  Each C5 joins the hotspot
        Serial monitor, 115200, at boot.

        PASS: "[sta] joined  channel 6  band 2.4GHz  rssi -xx  ip 10.89.66.x"
        FAIL: "band 5GHz"      -> JOIN_5G_ONLY is not 0
              "FAILED to join" -> SSID or password wrong, or hotspot off
```

```
[ ] C7  Camera joins and serves
        Serial shows its IP. Open http://<camera-ip>:81/stream in a browser.

        PASS: you see video.
        FAIL: it is 2.4 GHz only - confirm the hotspot is not on 5 GHz.
```

## D. End to end with real hardware (25 min)

```
[ ] D1  Hotspot on. Gas drone powered. Pi running gs_server.
        LiDAR drone powered.

        PASS, on the dashboard:
          - DRONE chip green
          - packet count climbing
          - 3D map filling as you carry the aircraft around by hand
          - CAM chip green and video live
        FAIL: check each C5's serial for the join line.
```

```
[ ] D2  Gas readings appear
        Wait 90 s from powering the gas drone.

        PASS: methane and CO show numbers, panel says
              "raw sensor reading - no edge assessment"
        BEFORE 90 s it says "preheating" - that is correct, not a fault.
```

```
[ ] D3  Carry the LiDAR drone slowly from floor to head height, by hand,
        props off, walking a small circle.

        PASS: the 3D map builds a recognisable room, not a flat ring and
              not a starburst.
        STARBURST -> land, send CALGYRO, power cycle the aircraft.
        FLAT RING -> you did not change height. The vertical sweep is what
                     makes it 3D.
```

```
[ ] D4  FLY IT. Tethered or low, over something soft.

        PASS: it hovers under control AND the dashboard keeps updating the
              whole time - packets climbing, altitude moving, no gaps.
        WHY:  motor vibration and current draw are what break I2C sensors
              and wifi links. A bench test proves nothing about this.
        FAIL: if telemetry drops the moment the motors spin, that is a
              power or grounding problem and you need to know tonight.
```

**D4 is the item people skip and regret.** Everything else you have tested
sitting still.

## E. Pack (10 min)

```
[ ] E1  Two charged LiPo packs per aircraft, plus one spare
[ ] E2  LiPo charger and its power brick
[ ] E3  FS-i6 transmitter - CHECK ITS AA BATTERIES
[ ] E4  Pi power supply (the proper 5 V 3 A one, not a phone charger)
[ ] E5  USB cables: one micro, one USB-C, for reflashing in the room
[ ] E6  Laptop charger
[ ] E7  Phone charged - it is the access point, and hotspot drains it fast
[ ] E8  Prop guards, spare props, hex driver
[ ] E9  This checklist and DEMO_TOMORROW.md, on paper or on your phone
[ ] E10 The Pi's IP written down
```

---

# MORNING OF — 20 minutes at home

```
[ ] M1  Charge everything that is not already charged
[ ] M2  Power the whole system once, exactly as in D1, and confirm the
        dashboard comes up. Ten minutes.
[ ] M3  Power it all down and pack it in the order you will unpack it:
        hotspot -> Pi -> gas drone -> lidar drone -> camera
```

Do M2 even though it worked last night. The failure you are looking for is
the one that appears after a power cycle.

---

# THIRTY MINUTES BEFORE — in the room

Order matters. Each step needs the one before it.

```
[ ] T1   Phone hotspot ON, 2.4 GHz. Check it did not reset to 5 GHz.
[ ] T2   Power the GAS drone. Preheat starts now. (90 s)
[ ] T3   Power the Pi. Wait for boot.
[ ] T4   Laptop onto A15. Confirm - not campus wifi, not mobile data.
[ ] T5   ssh geonetra@<ip>
         sudo systemctl stop geonetra 2>/dev/null; pkill -f gs_server.py
         cd ~/DEMO/groundstation && python3 gs_server.py
[ ] T6   Open http://<ip>:8000/  -- ONE browser tab only.
[ ] T7   Power the LiDAR drone. DRONE chip green, packets climbing.
[ ] T8   Power the camera. CAM chip green, video live.
[ ] T9   Confirm atmosphere has left "preheating".
[ ] T10  Fly a 30-second sweep to seed the 3D map, then land. Walking in
         to a map that already has shape is much stronger than starting
         from an empty box.
[ ] T11  Close every other browser tab. Full screen. Screen sleep OFF.
[ ] T12  Phone on charge - it is the access point.
```

**One browser tab.** Every open tab is another websocket pulling the full
telemetry stream through a 2.4 GHz channel already carrying video.

---

# IF IT GOES WRONG, IN ORDER

| Symptom | First thing to try |
|---|---|
| Dashboard will not load | laptop on the wrong network |
| DRONE chip red | C5 did not join - check its serial |
| Everything red, nothing works | hotspot reset itself to 5 GHz |
| Dashboard loads, no data | old gs_server still holding udp/9000 - `pkill -f gs_server` |
| Dashboard stutters | unplug the camera; video is most of the traffic |
| Map is a starburst | land, `CALGYRO`, power cycle |
| Map is a flat ring | fly the vertical sweep |
| Gas shows "preheating" | wait - it is 90 s and it is correct |
| Aircraft will not fly | run `sim_two.py` and present the data path |

**The last row is your real safety net.** The simulator emits the exact wire
format the aircraft does, and the dashboard cannot tell the difference. If
the flying half fails completely, you can still show the entire sensing and
network story. Have that terminal ready before you start:

```bash
cd ~/DEMO/groundstation && python3 sim_two.py --hazard --nodes 2
```

Do not hide it if you use it. *"The aircraft is grounded, so this is the
simulator driving the same interface over the same wire format."* Stating it
costs you nothing. Being caught costs you everything.
