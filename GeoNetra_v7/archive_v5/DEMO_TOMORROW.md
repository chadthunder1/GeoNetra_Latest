# GeoNetra — demo setup for tomorrow

**What you are showing:** the LiDAR drone flies manually on the FS-i6, its
sensor data reaches the Raspberry Pi 4 over Wi-Fi, and the dashboard renders
it live. No MEC. The dashboard says **RAW TELEMETRY** across the top
and every number on it is a measurement, not an assessment.

That is a complete, honest demo. Do not let anyone tell you the missing
edge processing is a gap — it is the next stage, and the guide for it is in
`MEC_SETUP.md`.

---

## 1. The network — everything on the A15 hotspot, 2.4 GHz

Decision made: one network, 2.4 GHz, camera included.

```
           PHONE HOTSPOT "A15"   2.4 GHz ch 6   WPA2
                            |
   +---------+--------------+--------------+-----------+
   |         |              |              |           |
 Pi 4    laptop        LiDAR C5        gas C5      ESP32-CAM
10.89.66.233           (flying)      (on bench)   (2.4 only)
```

**Client-to-client traffic already works on this hotspot** — you SSH'd from
the laptop to the Pi across it, which is the exact path the drones need. No
AP isolation. That was the one thing that could have broken this plan.

What you gain: live video, and one network to explain instead of two.
What you give up: the 5 GHz claim, for today. Say it plainly —

> *"The C5 boards and the firmware are 5 GHz; the only access point
> available today was a single-band 2.4 GHz hotspot, so we ran everything
> there. The band is a setting, and the boards report which one they are on
> at boot."*

That is a stated constraint, not a hole. Judges respect it.

### Before anything else: fix the hotspot's address

The Pi has moved twice already because the hotspot hands out new DHCP
leases. On the Pi, check mDNS works so the address stops mattering:

```bash
ping -c 2 KIIT-GeoNetra.local
```

If it answers, use `KIIT-GeoNetra.local:8000` in the browser tomorrow and
you will never chase an IP again. If it does not:

```bash
sudo apt install -y avahi-daemon && sudo systemctl enable --now avahi-daemon
```

## 2. Firmware settings — check these before you flash

**Four boards need flashing.** The network settings changed today, so all
four need reflashing even if nothing else about them did.

### Both ESP32-C5 link boards (`drone_link_c5.ino`)

| Setting | LiDAR drone | Gas drone |
|---|---|---|
| `DRONE_ID` | `"lidar"` | `"gas"` |
| `NET_MODE` | `NET_JOIN` | `NET_JOIN` |
| `JOIN_SSID` | `"A15"` | `"A15"` |
| `JOIN_PASS` | your hotspot password | same |
| `JOIN_5G_ONLY` | `0` | `0` |

`LINK_ROLE` is ignored in `NET_JOIN` — both boards are stations and the
phone is the access point. **`JOIN_5G_ONLY` must be 0**: a radio locked to
5 GHz will never see a 2.4 GHz hotspot, and the failure is silent.

At boot each should print:

```
[wifi] band AUTO - will take 2.4 GHz if that is what is offered
[sta] joined  channel 6  band 2.4GHz  rssi -52  ip 10.89.66.x
```

### ESP32-CAM (`drone_cam.ino`)

| Setting | Value |
|---|---|
| `STA_SSID` | `"A15"` |
| `STA_PASS` | your hotspot password |

### LiDAR drone — ESP32-S3 (`drone_fc_s3.ino`)

| Setting | Value |
|---|---|
| `AIRCRAFT` | `AC_LIDAR` |
| `HAVE_ESCS` | `0` |
| `FLIGHT` | `FC_LISTEN` if the iBUS wire is fitted, else `FC_NONE` |

### Gas drone — ESP32-S3

| Setting | Value |
|---|---|
| `AIRCRAFT` | `AC_GAS` |
| `HAVE_ESCS` | `0` |
| `FLIGHT` | `FC_NONE` |

Arduino IDE, all boards: **Tools → USB CDC On Boot → Enabled**.

## 3. Run order on the day

```
[ ] 1. Turn the hotspot on FIRST, and leave it on 2.4 GHz. Everything
       else joins it, so nothing works until it exists.

[ ] 2. Power the GAS drone. Gas preheat is 90 seconds and starts now -
       do this while you set up the rest and it will be calibrated
       before anyone is watching.

[ ] 3. Confirm the Pi is on the hotspot:
          ssh geonetra@KIIT-GeoNetra.local
          hostname -I                  # 10.89.66.x

[ ] 4. Start the ground station. Do NOT set GEONETRA_MEC - its absence
       is what puts the dashboard in raw mode:
          cd ~/geonetra
          python3 gs_server.py
       It should print:  [mec] NOT CONFIGURED - set GEONETRA_MEC

[ ] 5. Laptop on the hotspot, open
          http://KIIT-GeoNetra.local:8000/

[ ] 6. Power the LiDAR drone. Within a few seconds:
          - DRONE chip green
          - packet count climbing in the footer
          - the 3D map starts filling in

[ ] 7. Power the camera if it is not already. The CAM chip goes green and
       video appears. If it stays dark, check its serial for the join.

[ ] 8. Check the atmosphere panel has left "preheating".
```

**Everything on one hotspot means everything shares one 2.4 GHz channel** —
telemetry, video, and the room's phones. If the dashboard stutters, the
first thing to try is turning the video off (unplug the camera): it is by
far the biggest consumer, and the sensing data is what you are showing.

## 4. What the panel will see

| Panel | Shows | Source |
|---|---|---|
| Banner | **RAW TELEMETRY** — measured, not assessed | — |
| 3D map | LiDAR returns stacked by altitude, coloured by height | built on the Pi |
| Atmosphere | methane and CO in ppm, raw | gas drone |
| Range | drone → Pi, drone → nearest node, with error bars | RSSI path loss |
| Flight | altitude, SENSING, RC link, throttle, pilot sticks | LiDAR drone |
| Footer | nearest return, sweep height range, beams/scan, packets, battery | raw |
| Video | live MJPEG | camera, straight to your browser |
| MEC chip | **MEC OFF**, red | honest |

The map is built by stacking the 2D scans by altitude and de-rotating each
one by yaw. That is geometry, not analysis — there is no hazard
classification and no verdict, because those belong at the edge.

**Fly the sweep.** Climb slowly to about a metre and come down slowly. The
cloud is built from altitude-tagged slices, so a slow vertical sweep gives
you a room; hovering at one height gives you a single ring.

---

## 5. Rehearse it tonight, with no hardware at all

```bash
cd ~/geonetra          # or the groundstation folder on your laptop
python3 gs_server.py                        # terminal 1
python3 sim_two.py --hazard --nodes 2       # terminal 2
```

Open `http://localhost:8000/`. You should see exactly what you will see
tomorrow: RAW TELEMETRY, a room building in the 3D map, gas ppm climbing
after preheat, ranges, pilot sticks.

Do this tonight. If something is wrong with the dashboard you want to find
it now, not in front of an audience.

---

## 6. What to say — six minutes

1. **Dashboard up, nothing flying.** "Two aircraft. One carries a 360° LiDAR,
   one carries methane and CO sensors. Everything you are about to see is
   measured on the aircraft and streamed live to this Raspberry Pi."

2. **Point at the banner.** "It says RAW TELEMETRY deliberately. This is the
   measurement layer. The analytics that turn it into a re-entry decision
   run at a 5G edge node, and that is the next stage of the project — we
   are showing you the data path first, because that is the part that has
   to be right."

3. **Pilot lifts to about a metre and comes down slowly.** Watch the 3D map
   fill in. "That climb *is* the survey. The scanner sees one horizontal
   slice at a time, so the vertical sweep is what turns it into a section
   of the roadway."

4. **Walk toward the aircraft.** Nearest return in the footer drops. "That
   is a live measurement, 40 beams per scan."

5. **Point at the atmosphere panel.** "Raw ppm, no interpretation. Methane
   against a lower explosive limit of 50,000 ppm, carbon monoxide against
   the 8-hour exposure limit. Turning those into a verdict is the edge's
   job."

6. **Ranges.** "No GPS underground. Position comes from signal strength to
   fixed wall nodes, and we show the error bar rather than hiding it."

7. **Close on the architecture.** "The drone measures. The network moves it.
   The edge decides. Today you have seen the first two."

### Say these before you are asked

- **The drone link is Wi-Fi, not 5G.** The 5G hop is the Pi's uplink to the
  edge, which is the next stage. Do not let these blur together — conflating
  them in front of telecom people is the fastest way to lose the room.
- **Today it is 2.4 GHz because that is the access point we had.** The C5
  boards and the firmware are 5 GHz; the band is one setting, and the boards
  print which one they joined at boot. Volunteer this rather than being
  caught by it.
- **The aircraft is flown manually.** There is no autonomy in this demo.
- **This is not a load assessment.** Geometry and atmosphere only. No
  material data, no support geometry, no strain measurement.

---

## 7. If something breaks

| Symptom | Cause | Fix |
|---|---|---|
| DRONE chip red, no packets | C5 not joined | check gas drone is powered and its serial says `[ap] ... up` |
| Pi will not join GEONETRA_5G | wrong band or country | `iw reg get` should say country IN; `iw dev wlan0 link` should show freq 5180 |
| Dashboard blank, "no scans yet" | LiDAR not spinning or not wired | check `[lid]` lines on the S3 serial |
| Atmosphere shows "preheating" | less than 90 s since power-on | wait; it is not a fault |
| 3D map is a flat ring | aircraft hovered at one height | fly the vertical sweep |
| 3D map is a starburst | yaw is wrong in the scan | land, `CALGYRO`, restart the aircraft |
| Video panel empty | camera not joined | check its serial output for the join line |
| Dashboard stutters | 2.4 GHz congestion | unplug the camera - video is the bulk of the traffic |
| Dashboard laggy | too many browser tabs on the Pi's socket | close spare tabs; only one viewer needed |

**Bring:** a spare charged LiPa for each aircraft, the USB cable for
reflashing, and your laptop with `sim_two.py` ready. If the flying half
fails entirely, run the simulator and present the data path — it emits the
exact same wire format, and the dashboard cannot tell the difference.
