# GeoNetra — two aircraft, camera, Raspberry Pi 4

Built for the **Edgehax ESP32-S3-PRO**, the **ESP32-C5-MINI_V1.0**, the
**AI-Thinker ESP32-CAM** and a **Raspberry Pi 4**.

```
drone_fc_s3/drone_fc_s3.ino       ONE sketch, both aircraft (#define AIRCRAFT)
drone_link_c5/drone_link_c5.ino   ONE sketch, both link boards (#define DRONE_ID, LINK_ROLE)
drone_cam/drone_cam.ino           ESP32-CAM, LiDAR aircraft, 2.4 GHz MJPEG
groundstation/gs_server.py        Pi 4 - UDP ingest, web server
groundstation/dashboard.html      two aircraft + live video, single file, no CDN
groundstation/sim_two.py          rehearse everything with no hardware
wiring_v5.html                    the schematic
```

---

## 1. Read this before you buy anything

Three facts collide, and they decide your whole ground network:

1. The **ESP32-CAM is an original ESP32 — 2.4 GHz only.** No setting makes it
   join a 5 GHz SSID.
2. The **ESP32-C5s must be on 5 GHz.** That is the entire reason those boards
   are in the build. Putting them on 2.4 GHz to unify the network throws away
   the thing you are demonstrating.
3. The **Raspberry Pi 4 has one Wi-Fi radio.** It is dual-*band* but not
   dual-*radio*: it can be on 2.4 GHz **or** 5 GHz at any moment, as AP or as
   station, never both.

So the Pi cannot, on its onboard Wi-Fi alone, be on the 5 GHz network with the
C5s *and* the 2.4 GHz network with the camera. Something has to give. Three
ways out, in the order I'd pick them:

### Option A — a dual-band router (recommended)

Your project already has a **RUTX50**. Any dual-band router works, including a
₹1500 one.

```
Router  ->  GEONETRA_5G   5 GHz    both ESP32-C5s
        ->  GEONETRA_24   2.4 GHz  ESP32-CAM
Pi 4    ->  ethernet to the router
```

One subnet, the Pi reaches everything, the dashboard shows video inline, no
driver work, no hostapd. **The two SSIDs must have different names** — if they
share one, the C5 will happily associate on 2.4 GHz and everything will still
"work", just on the band you were trying to get off.

Set both C5s to `ROLE_STA`, the camera to `MODE_STA`.

### Option B — a USB Wi-Fi dongle on the Pi 4 (~₹700)

Gives the Pi its second radio.

```
wlan0 (internal)  ->  2.4 GHz AP  GEONETRA_24   ESP32-CAM joins
wlan1 (USB, ac)   ->  5 GHz station           joins the gas C5's SoftAP
```

```bash
# internal radio becomes the 2.4 GHz AP for the camera
sudo nmcli con add type wifi ifname wlan0 con-name geo24 autoconnect yes ssid GEONETRA_24
sudo nmcli con modify geo24 802-11-wireless.mode ap 802-11-wireless.band bg \
     802-11-wireless.channel 6 ipv4.method shared \
     wifi-sec.key-mgmt wpa-psk wifi-sec.psk "REDACTED"
sudo nmcli con up geo24

# dongle joins the drones' 5 GHz network
sudo nmcli dev wifi connect GEONETRA_5G password REDACTED ifname wlan1
```

Gas C5 = `ROLE_AP`, LiDAR C5 = `ROLE_STA`, camera = `MODE_STA`.
**View the dashboard on the Pi's own screen** in this setup — the camera lives
behind the Pi's NAT, so a laptop plugged into the Pi's ethernet cannot reach it
without adding a route.

### Option C — no extra hardware, two screens

```
Pi 4 + both C5s   ->  the gas C5's 5 GHz SoftAP   (telemetry, dashboard)
ESP32-CAM         ->  its own 2.4 GHz SoftAP      (video, viewed separately)
```

Set the camera to `MODE_SOFTAP`. A phone or laptop joins `GEONETRA_CAM` and
opens `http://192.168.4.1:81/stream`. Costs nothing, works today, but the video
is not in the dashboard — it is a second screen you hold up.

---

## 2. What these boards forced to change

**The S3-PRO does not break out GPIO9 or GPIO10.** The header carries IO0–IO8,
IO13–IO21, IO35–IO42, IO45–IO48, plus TX/RX. So:

| Was | Now | Why |
|---|---|---|
| SCL GPIO9 | **GPIO16** | GPIO9 does not exist on this header |
| VBAT GPIO10 | **GPIO8** | GPIO10 does not exist; ADC1 is GPIO1–10, so battery sense had to land inside GPIO1–8 |
| SDA GPIO8 | **GPIO15** | GPIO8 was needed for the battery divider |
| LiDAR GPIO15 | **GPIO18** | GPIO15 became SDA |
| Link RX GPIO18 | **GPIO21** | GPIO18 became the LiDAR |
| LED GPIO21 | **GPIO47** | GPIO21 became the link RX |

**The C5-MINI stops at IO15.** No GPIO23 or GPIO24, so the UART to the flight
controller is **IO4 (RX)** and **IO5 (TX)**. IO2 and IO7 left free — strapping
pins. TXD/RXD belong to the USB console.

**Check the S3-PRO for a 5 V / VIN pin before wiring power.** The right-hand
header shows `RST 3V3 3V3`. If there is no 5 V input broken out, power it
through its USB-C port from the BEC. **Do not feed 5 V into a 3V3 pin.**

---

## 3. Pin map — ESP32-S3-PRO

Identical on both aircraft. Only the populated modules differ.

| Pin | Function | Fitted on |
|---|---|---|
| GPIO15 | I²C SDA — GY-87 + VL53L0X | both |
| GPIO16 | I²C SCL — GY-87 + VL53L0X | both |
| GPIO8 | VBAT via 100k/27k divider | both |
| GPIO17 | UART1 TX → C5 **IO4** | both |
| GPIO21 | UART1 RX ← C5 **IO5** | both |
| GPIO14 | active buzzer + | both |
| GPIO47 | LED anode via 330 Ω | both |
| GPIO13 | safety button → GND | both |
| GPIO4/5/6/7 | ESC 1/2/3/4 signal | both |
| GPIO1 | MQ-4 AOUT via 10k/15k | **gas only** |
| GPIO2 | MQ-7 AOUT via 10k/15k | **gas only** |
| GPIO18 | YDLIDAR X2 TX | **lidar only** |
| 3V3 | GY-87 VCC, VL53L0X VIN | both — **not 5 V** |

Left alone: GPIO0, GPIO3, GPIO45, GPIO46 (strapping), GPIO19/20 (native USB),
GPIO35–42 (may be PSRAM or the microSD slot).

## 4. Pin map — ESP32-C5-MINI_V1.0

| Pin | Function |
|---|---|
| IO4 | UART1 RX ← S3 GPIO17 |
| IO5 | UART1 TX → S3 GPIO21 |
| 5V | from the PDB BEC — its own feed |
| GND | common with the S3 — **mandatory** |

## 5. ESP32-CAM — LiDAR aircraft

**Power only. No data wire to anything.**

| ESP32-CAM | Goes to |
|---|---|
| 5V | PDB 5 V BEC, **with a 470 µF electrolytic across 5 V/GND at the board** |
| GND | PDB ground |
| everything else | nothing |

It browns out on a thin 5 V rail — give it the capacitor and its own feed, not
a tap off the sensor rail. To flash: **GPIO0 → GND**, press reset, upload.
**Remove that jumper before flight** or it boots into the bootloader and you
get no video in front of the panel.

### Why it has its own radio

| Quantity | Value |
|---|---|
| 320×240 JPEG, quality 12 | 8–15 kB |
| …at 10 fps | ~1.2 Mbit/s |
| S3↔C5 UART at 921 600 baud | 921.6 kbit/s raw |
| …after 8N1 framing | ~740 kbit/s |
| …already carrying 10 Hz telemetry, 5 Hz sectors, 2 Hz scans | less again |

Video does not fit. Forcing it through means 2–3 fps or a starved scan stream,
and the scan stream is what the analytics needs. *"We measured the link budget
and gave video its own radio"* is an engineering answer; *"everything goes over
one link"* is a slogan that collapses under one question.

**The video never touches the Pi.** The dashboard points an `<img>` straight at
the camera's own MJPEG server, so frames go camera → browser. On a Pi 4 that is
the difference between a smooth stream and a ground station that stops
answering.

---

## 6. Building

**Board manager:** `esp32` by Espressif, **3.3.0 or newer** — older versions
have no C5 support and no `setBandMode()`.
**Library:** `VL53L0X` by Pololu. The only external dependency.

| Sketch | Board | Set before flashing |
|---|---|---|
| `drone_fc_s3` | ESP32S3 Dev Module | `AIRCRAFT` = `AC_GAS` or `AC_LIDAR` |
| `drone_link_c5` | ESP32C5 Dev Module | `DRONE_ID`, `LINK_ROLE` |
| `drone_cam` | AI Thinker ESP32-CAM | `CAM_MODE`, `STA_SSID` |

Five flashes. Label each board as you go — a link board with the wrong
`DRONE_ID` looks perfectly healthy and reports under the other aircraft's name.

---

## 7. Running it

```bash
sudo apt install -y python3-pip
pip install fastapi uvicorn websockets --break-system-packages
cd groundstation
python3 gs_server.py
```

Open `http://<pi-address>:8000/`. Three chips in the header — GAS, LIDAR, CAM —
go green as each source starts talking.

**Rehearse before the hardware exists:**

```bash
python3 gs_server.py            # terminal 1
python3 sim_two.py              # terminal 2
python3 sim_two.py --gas-event  # methane climbs through the alarm
```

The camera panel will say *connecting to 192.168.1.30* under the simulator —
that address does not exist, which is exactly what it should say.

### Commands

Every button is addressed, so one dashboard drives both aircraft:

```
ALL:ESTOP   GAS:MOTORTEST   LIDAR:CALGYRO   GAS:SKIPPREHEAT
```

The camera takes no commands — it only streams and reports.

---

## 8. Bring-up order

Per aircraft, on USB, **before any battery**:

```
[ ] Every stripboard cut verified with a multimeter
[ ] No short between 5 V and GND, or VBAT and GND
[ ] MQ dividers measured with 5 V applied - BOTH below 3.3 V   [gas]
[ ] GY-87 and VL53L0X on 3V3, not 5 V
[ ] S3 GPIO17 -> C5 IO4, S3 GPIO21 -> C5 IO5, grounds common
[ ] Camera has its 470 uF cap, and NO GPIO0 jumper                [lidar]
[ ] PROPELLERS OFF
```

1. **Network first.** Whichever option you chose in §1 — router up with two
   differently-named SSIDs, or dongle configured, or the gas C5's SoftAP live.
2. **C5s.** Serial at 115200. Must print `band 5GHz`. A channel below 15 means
   it came up on 2.4 GHz — stop and check the core version.
3. **S3s.** The I²C scan must find `0x68`, `0x77`, a magnetometer (`0x0D` or
   `0x1E`) and `0x29`. Then 3 s of gyro calibration — keep it still. Then, on
   the gas aircraft, the preheat countdown.
4. **Camera.** Serial at 115200. It prints its IP and
   `streaming on :81/stream`. Open that URL in a browser before you rely on the
   dashboard — it isolates a camera problem from a dashboard problem.

`PREHEAT_S` is 90 s so a demo is not held hostage. Real gas work needs the full
20 minutes, and the dashboard marks readings uncalibrated until it ends.

---

## 9. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| C5 prints channel < 15 | Old Arduino-ESP32 core | Update to 3.3.0+ |
| Camera never joins | It is on a 5 GHz SSID | It is 2.4 GHz only — give it a 2.4 GHz SSID with a different name |
| Camera panel says "connecting" forever | Browser cannot route to the camera | Same subnet? In option B, view on the Pi itself |
| Camera resets every few seconds | Brownout on the 5 V rail | Fit the 470 µF cap, give it its own feed |
| Camera boots to no video | GPIO0 jumper still fitted | Remove it |
| `esp_camera_init` fails | Ribbon not seated, or weak 5 V | Reseat the connector, check the rail under load |
| Telemetry stops after seconds | No common ground S3↔C5 | Add the ground wire |
| Garbage on the UART | TX↔TX instead of TX↔RX | S3 GPIO17→C5 IO4, S3 GPIO21→C5 IO5 |
| No magnetometer in the scan | Aux-bus bypass did not run | Confirm the MPU is at 0x68 first — the compass sits behind it |
| One drone under the other's name | Wrong `DRONE_ID` | Reflash that C5 |
| ppm absurd | Preheat skipped, or R0 in dirty air | Power-cycle in clean air, let the countdown finish |
| Motors twitch, don't spin | ESCs never calibrated | `CALIBRATE_ESCS 1`, props off |

---

## 10. Say these before you are asked

- **The drone links are 5 GHz Wi-Fi and 2.4 GHz Wi-Fi, not 5G.** Different
  things. The 5G hop is Pi → RUTX50 → KIIT 5G Lab MEC, and it is not in this
  build.
- **The camera has its own radio because the UART link budget said so** —
  1.2 Mbit/s of video into ~740 kbit/s of already-busy serial. Give the number,
  not the assertion.
- **No flight control here.** No PID, no arming, no takeoff — this is the
  sensing and telemetry half, deliberately.
- **No horizontal position sensor** anywhere in the project. IMU + baro +
  downward ToF give attitude and altitude and nothing else.
- **The Pi 4 has one Wi-Fi radio**, which is why the ground network looks the
  way it does. If someone asks why there is a router, that is the answer.
