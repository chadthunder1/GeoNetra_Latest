# GeoNetra — final presentation setup

**What is on screen:** LiDAR point cloud, live video, gas readings, ranges,
and the mesh node — all raw, straight from the ground station. No MEC.

**What flies:** the LiDAR drone only. The gas drone sits on the bench with
no propellers, powered, streaming methane and CO.

---

## 1. The network

You have both bands, so use the architecture the project was designed for.

```
                    ROUTER  (dual band, one LAN)
        5 GHz  ch 36                         2.4 GHz
          |                                     |
   +------+---------+----------+            ESP32-CAM
   |      |         |          |          (2.4 GHz only)
  Pi 4  laptop   gas C5    NODE C5 uplink
                              |
                       "GEONETRA_N1"  5 GHz ch 36
                              |
                        LiDAR drone C5   <-- flying, relayed AND ranged
```

The flying drone goes **through the node**. That is the point of the node:
it relays the drone's telemetry upstream and measures the drone's signal
strength to estimate range, both at once. It is also the part of this
project with no clear prior art, so it is worth putting on screen.

### The one thing you must verify first

**The 5 GHz and 2.4 GHz networks must be the same router and the same
subnet.** The camera is 2.4 GHz only and the Pi will be on 5 GHz; they can
only talk if they share a LAN.

Test it in ten seconds — camera powered on 2.4 GHz, then from the Pi:

```bash
ping -c 2 <camera-ip>
```

Replies: you have one LAN, everything below works.
No replies: they are separate networks. Put **everything on 2.4 GHz**
instead (§5 fallback) — losing the band split costs you less than losing
the camera.

---

## 2. Board settings — six boards

Get the Pi's address first and use it everywhere:

```bash
ssh geonetra@10.89.66.233 hostname -I
```

### NODE — `node_c5.ino`

| Setting | Value |
|---|---|
| `NODE_ID` | `"N1"` |
| `NODE_CHAINAGE` | **measure it** — metres from where you stand the Pi |
| `AP_SSID` | `"GEONETRA_N1"` |
| `AP_PASS` | `"REDACTED"` |
| `AP_CHANNEL` | `36` |
| `UP_SSID` | your router's **5 GHz** SSID |
| `UP_PASS` | its password |
| `GS_IP_STATIC` | the Pi's IP |

Boot output you want:

```
[ap ] GEONETRA_N1 up  channel 36  band 5GHz  ip 192.168.4.1
[sta] joined <your 5G ssid>  rssi -xx
[gs ] static ground station 10.89.66.233
```

### LiDAR drone C5 — `drone_link_c5.ino`  *(joins the NODE)*

| Setting | Value |
|---|---|
| `DRONE_ID` | `"lidar"` |
| `NET_MODE` | `NET_JOIN` |
| `JOIN_SSID` | `"GEONETRA_N1"` |
| `JOIN_PASS` | `"REDACTED"` |
| `JOIN_5G_ONLY` | `1` |
| `PI_IP` | **`"192.168.4.1"`** |

`PI_IP` is the **node**, not the Pi. The drone hands its telemetry to the
node, and the node relays it onward. Point it at the Pi directly and the
drone is not on that subnet, so nothing arrives.

### Gas drone C5 — `drone_link_c5.ino`  *(joins the router)*

| Setting | Value |
|---|---|
| `DRONE_ID` | `"gas"` |
| `NET_MODE` | `NET_JOIN` |
| `JOIN_SSID` | your router's **5 GHz** SSID |
| `JOIN_PASS` | its password |
| `JOIN_5G_ONLY` | `1` |
| `PI_IP` | the Pi's IP |

The gas drone is not flying, so it has no reason to go through the node.
Straight to the router is one less thing to fail.

### ESP32-CAM — `drone_cam.ino`

| Setting | Value |
|---|---|
| `STA_SSID` | your router's **2.4 GHz** SSID |
| `STA_PASS` | its password |
| `GS_IP` | the Pi's IP |

### LiDAR drone S3 — `drone_fc_s3.ino`

| Setting | Value |
|---|---|
| `AIRCRAFT` | `AC_LIDAR` |
| `HAVE_ESCS` | `0` |
| `FLIGHT` | `FC_LISTEN` if the iBUS wire is fitted, else `FC_NONE` |

### Gas drone S3 — `drone_fc_s3.ino`

| Setting | Value |
|---|---|
| `AIRCRAFT` | `AC_GAS` |
| `HAVE_ESCS` | `0` |
| `FLIGHT` | `FC_NONE` |

All boards: **Tools → USB CDC On Boot → Enabled**.

---

## 3. Run order

Order matters — each step needs the one before it.

```
[ ] 1. Router on, both bands up.

[ ] 2. Power the GAS drone. Preheat is 90 s and starts now.

[ ] 3. Power the NODE. Wait for "[ap ] GEONETRA_N1 up" on its serial, or
       for GEONETRA_N1 to appear in a phone's wifi list. Nothing
       downstream can join until it exists.

[ ] 4. Pi on the router's 5 GHz. Start the ground station:
          ssh geonetra@<pi-ip>
          sudo systemctl stop geonetra 2>/dev/null; pkill -f gs_server.py
          cd ~/DEMO/groundstation
          ~/geonetra/venv/bin/python gs_server.py

       Wanted:  [mec] NOT CONFIGURED - set GEONETRA_MEC

[ ] 5. Laptop on the router (either band). Open http://<pi-ip>:8000/
       ONE tab.

[ ] 6. Power the CAMERA. Console shows "[udp] lidar camera at ..."
       CAM chip green, video live.

[ ] 7. Power the LiDAR drone. Console shows the link board. DRONE chip
       green, packets climbing, 3D map filling.

[ ] 8. Check the MESH line shows "N1 @ x m ... 1 peer". One peer means the
       drone is associated to the node and being ranged.

[ ] 9. Check the atmosphere panel has left "preheating".
```

---

## 4. What the panel sees

| Panel | Shows |
|---|---|
| Banner | **RAW TELEMETRY** — measured, not assessed |
| 3D map | LiDAR returns stacked by altitude, coloured by height, built on the Pi |
| Video | live MJPEG, camera straight to the browser |
| Atmosphere | methane and CO in ppm, raw, from the bench aircraft |
| Range | drone → ground station, drone → nearest node, both with error bars |
| Mesh | node id, chainage, band, channel, uplink RSSI, peer count, buffered |
| Footer | nearest return, sweep range, beams/scan, packets, battery |
| MEC chip | **MEC OFF**, red |

**Fly the sweep.** Climb slowly to about a metre, hold, come down slowly.
The cloud is stacked from altitude-tagged slices: a vertical sweep gives
you a room, hovering at one height gives you a ring.

---

## 5. Fallbacks, decided in advance

| If | Do |
|---|---|
| Node will not come up | LiDAR C5: `JOIN_SSID` → router 5 GHz, `PI_IP` → Pi's IP. Everything works except node ranging. |
| Pi cannot join 5 GHz | put Pi, both C5s and the node uplink on 2.4 GHz. `JOIN_5G_ONLY` → `0`. Say the band was what the venue offered. |
| Camera cannot reach the Pi | the two bands are not one LAN. Move everything to 2.4 GHz. |
| Dashboard stutters | unplug the camera. Video is most of the traffic and the sensing data is the point. |
| Aircraft will not fly | `python3 sim_two.py --hazard --nodes 2` and present the data path. Say you are using the simulator. |

Each of those is one setting. Decide them now, not in the room.

---

## 6. What to say

1. **Dashboard up.** "Two aircraft. One carries a 360° LiDAR and a camera,
   one carries methane and CO. Everything here is measured on the aircraft
   and streamed live to this Raspberry Pi."

2. **The banner.** "It says RAW TELEMETRY on purpose. This is the
   measurement layer. The analytics that turn it into a re-entry decision
   run at a 5G edge node — that is the next stage, and we are showing the
   data path first because that is the part that has to be right."

3. **Fly the sweep.** "That climb *is* the survey. The scanner sees one
   horizontal slice at a time; the vertical sweep is what makes it a
   section of the roadway."

4. **The mesh line.** "That node is doing three jobs at once. It relays the
   drone's telemetry, it measures the drone's range from signal strength,
   and if the uplink drops it buffers and flushes later *with the position
   the data was recorded at*. That combination is the part of this project
   we could not find prior art for."

5. **Ranges.** "No GPS underground. Position comes from signal strength to
   fixed nodes, and we show the error bar rather than hiding it."

6. **Gas.** "Raw ppm, no interpretation. Methane against a lower explosive
   limit of 50,000 ppm. Turning that into a verdict is the edge's job."

### Volunteer these before you are asked

- **The drone links are Wi-Fi, not 5G.** The 5G hop is the Pi's uplink to
  the edge, and that is the next stage. Conflating the two in front of
  telecom people is the fastest way to lose the room.
- **The aircraft is flown manually.** No autonomy in this demo. What is
  automated is the sensing and the network.
- **This is not a load assessment.** Geometry and atmosphere only. No
  material data, no support geometry, no strain measurement.
