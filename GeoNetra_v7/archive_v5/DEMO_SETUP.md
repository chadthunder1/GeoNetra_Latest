# GeoNetra — demo setup, MEC, and the honest network story

Everything below matches the code in this folder. Connections are unchanged
from the wiring page — nothing on the vero board moves.

---

## 1. What the demo does

```
  pilot arms on the FS-i6  ->  lifts to about 1 m  ->  holds, collecting
                                                        |
                     the climb and the descent ARE      v
                     the LiDAR altitude sweep       lands, disarms
```

A **pilot flies the aircraft manually** on an FS-i6. There is no autonomy
and no altitude hold. The aircraft does not translate: it goes up, holds,
comes down. That vertical sweep is exactly what the MEC needs to stack 2D
slices into a 3D cloud, so the flight the pilot flies and the sensing
requirement are the same thing.

The ground station no longer commands the flight. It can cut the motors
(E-STOP) and nothing else. The person holding the transmitter is in charge.

---

## 2. Flight control — read all of this before you fit a propeller

**The ESP32-S3 is now the flight controller.** It reads the FS-i6 over
iBUS, estimates attitude from the GY-87, runs an angle-mode stabilisation
loop on core 1 at 500 Hz, and drives the four ESCs directly.

This is new code. It has never flown. Every gain in section 2 of the sketch
is a starting point, not a known-good setting. Work the ladder below in
order; the expensive lesson is always the rung somebody skipped.

### 2.1 Wiring — ESCs on the receiver, iBUS also to the ESP32

The receiver does two jobs at once: it drives the ESCs from its PWM channel
pins, and it streams the same channel data out of its iBUS port to the
ESP32, which only listens.

**Flight path — the ESP32 is not in it:**

| From | To |
|---|---|
| ESC 1 signal + GND | FS-iA6B **CH1** |
| ESC 2 signal + GND | FS-iA6B **CH2** |
| ESC 3 signal + GND | FS-iA6B **CH3** |
| ESC 4 signal + GND | FS-iA6B **CH4** |
| one ESC red (+5 V) | receiver + rail |
| other three ESC red | tape off - paralleled BECs fight |

**Telemetry path — one extra wire:**

| From | To |
|---|---|
| FS-iA6B **`Servo` (i-BUS/S.BUS)** signal | **ESP32 GPIO44** (pin marked RX) |
| receiver GND | ESP32 GND (already common through the PDB) |

Use `Servo`, not `SENS`. `SENS` is a telemetry sensor input.

**Level check first.** The ESP32-S3 is not 5 V tolerant and FS-iA6B units
ship driving iBUS at either 3.3 V or 5 V. Measure the idle voltage on the
signal pin with the receiver bound and powered:

| Reading | Do this |
|---|---|
| ~3.3 V | wire straight to GPIO44 |
| ~5 V | 1 kO series, 2 kO to GND, tap to GPIO44 |

**Sensing side — unchanged:**

| ESP32-S3 pin | Connects to |
|---|---|
| GPIO15 / GPIO16 | GY-87 + VL53L0X, SDA / SCL |
| GPIO1 / GPIO2 | MQ-4 / MQ-7 *(gas aircraft)* |
| GPIO18 | YDLIDAR X2 TX *(LiDAR aircraft)* |
| GPIO8 | battery divider |
| GPIO17 / GPIO21 | ESP32-C5 link, TX / RX |
| GPIO13 / GPIO14 / GPIO47 | button / buzzer / LED |
| **GPIO4, 5, 6, 7** | **nothing - the ESCs are on the receiver** |
| GPIO44 | **iBUS in (new)** |

Firmware ships as `FLIGHT = FC_LISTEN`, `HAVE_ESCS = 0`. The ESP32 parses
the pilot's sticks and publishes them alongside the sensor data; it never
drives an ESC and has no arming logic. If it reboots mid-flight the
aircraft does not notice.

### 2.1.1 Test this before you trust it — 60 seconds

Some FlySky receivers share the PPM pin with the PWM channels, so enabling
serial output kills the servo outputs. The FS-iA6B has physically separate
connectors and should run both at once, but **confirm it on your unit
before you rely on it**:

```
[ ] Propellers OFF. Battery in. Transmitter on.
[ ] iBUS wired to GPIO44 as above.
[ ] Send RC from the dashboard or serial console.
    -> six channel values that move with the sticks = iBUS works.
[ ] Now move the throttle stick a little and watch/listen to the motors.
    -> motors respond = PWM still works alongside iBUS. Both jobs at once.
```

If the motors go dead the moment iBUS is connected, the two outputs are
mutually exclusive on your unit. Then choose: unplug the iBUS wire and set
`FLIGHT = FC_NONE` (you lose only the stick logging), or move the ESCs to
GPIO4-7 and set `FLIGHT = FC_ONBOARD`, which is the full flight controller
in section 10b.

### 2.1.2 What the stick logging buys you

Pilot input arrives in telemetry as `sticks:[roll,pitch,throttle,yaw]` and
`rc`, timestamped in the same message as altitude, gas and attitude. On the
dashboard it reads as a `pilot R… P… T… Y…` line under the state.

That is worth having in front of a panel: when methane rises, you can show
that the aircraft was holding station and the reading was not an artefact
of the pilot climbing into a pocket of it. It costs one wire and no
authority.

### 2.1.3 Still no mixer anywhere

With the ESCs on the receiver, nothing mixes four motor outputs from three
attitude corrections. One stick moves one motor, and a multirotor has no
passive stability, so it cannot hover this way. Listening to the receiver
does not change that - the ESP32 has no authority by design.

If it must fly: a commercial FC between receiver and ESCs (nothing here
changes), or `FLIGHT = FC_ONBOARD` + `HAVE_ESCS 1` with the ESC leads moved
to GPIO4-7 and the bring-up ladder in 2.5.

### 2.2 Transmitter setup, FS-i6

```
[ ] Bind the FS-iA6B to the FS-i6
[ ] System -> RX Setup -> Output mode -> iBUS  (not PPM, not PWM)
[ ] Channel order AETR (the default): ch1 roll, ch2 pitch, ch3 throttle,
    ch4 yaw
[ ] Assign SwA to channel 5. That switch is ARM.
[ ] Failsafe: set ch3 (throttle) to its lowest value on signal loss.
    Our own 250 ms timeout is the real protection, but set this too.
[ ] Sub-trims and endpoints at default, so 1000/1500/2000 mean what the
    firmware thinks they mean
```

Check it before anything is powered with props on: send `RC` from the
dashboard or the serial console and read the six channel values. Move each
stick and confirm the right number moves, and in the direction you expect.

### 2.3 Arming

Arming needs **all** of: a live iBUS link, SwA up, throttle at the bottom,
and SwA having been seen *down* at least once since boot. That last one
means a transmitter switched on with the switch already up will not arm the
aircraft under your hand.

**The props spin the moment you arm.** That is deliberate — it is the only
unambiguous signal that the aircraft is live.

It disarms instantly on: SwA down, transmitter lost for 250 ms, E-STOP from
the dashboard, the GPIO13 button, or IMU failure.

### 2.4 The polarity check — do this before the first flight

Three signs in the sketch depend on how the GY-87 sits on your frame and
which way your propellers are handed: `ROLL_SIGN`, `PITCH_SIGN`,
`YAW_SIGN`. Getting one wrong is positive feedback — the aircraft flips on
takeoff, immediately, every time. It is also trivial to check.

**Propellers OFF. Battery connected. Arm, throttle just above idle.** Then
send `MOTORS` repeatedly while you tilt the airframe by hand:

| Tilt the aircraft | Motors that must SPEED UP |
|---|---|
| Roll it to the **right** | M1 rear-right, M2 front-right (the right pair) |
| Roll it to the **left** | M3 rear-left, M4 front-left |
| Pitch **nose down** | M2 front-right, M4 front-left (the front pair) |
| Pitch **nose up** | M1 rear-right, M3 rear-left |

The aircraft is trying to push itself back to level, so **the side you tilt
DOWN is the side that must speed up**. If roll is backwards, flip
`ROLL_SIGN` to `-1`. If pitch is backwards, flip `PITCH_SIGN`. Do not
rewire anything.

Yaw cannot be checked this way — it needs props. Check it on the tether: a
right rudder input must yaw the nose right. If it goes left, flip
`YAW_SIGN`.

### 2.5 Bring-up ladder

```
[ ] FLIGHT = FC_NONE. Flash. Confirm sensors and telemetry still work.
[ ] FLIGHT = FC_ONBOARD, props OFF. Send RC - all six channels correct.
[ ] Props OFF. Arm and disarm ten times. Watch MOTORS: idle on arm,
    1000 on disarm. Confirm throttle-up refuses to arm.
[ ] Props OFF. Arm, then switch the transmitter OFF. Motors must stop
    within a quarter second and the state must read RCLOSS.
[ ] Props OFF. The polarity check in 2.4. All four rows must pass.
[ ] Props ON, aircraft TETHERED or in a net, on a soft floor.
    Lift just enough to unload the legs. Check it does not oscillate and
    that yaw goes the right way. Land. This is where you tune (2.6).
[ ] Free hover at 0.3 m over grass or a mat. Then 1.0 m.
```

Nobody within 3 m. Eye protection. Somebody other than the pilot with a
finger on the GPIO13 button.

### 2.6 Tuning, if it needs it

On the tether, at just under hover throttle:

- **Fast buzzing or a hot motor** → `RATE_D` too high. Halve it.
- **Slower wobble that builds** → `RATE_P` too high. Reduce by 20 % and
  retry.
- **Sloppy, drifts away from level, feels vague** → `RATE_P` too low.
  Raise by 20 %.
- **Slowly rocks back and forth over about a second** → `RATE_I` too high.
- **Level but leans steadily one way** → gyro not zeroed. Land, disarm,
  send `CALGYRO` with the aircraft still.
- **Too twitchy for the pilot** → lower `MAX_ANGLE_DEG` to 15. It makes the
  aircraft calmer without touching the loop.

Change one number at a time and write down what you changed.

### 2.7 If it will not behave

`FLIGHT = FC_NONE` puts a commercial flight controller back in charge: the
FS-iA6B goes to the FC instead of to us, the FC flies the aircraft, and
this board goes back to being pure sensing and telemetry. Nothing else in
the system changes — the MEC, the dashboard and the node mesh do not know
or care what is stabilising the aircraft. That is a legitimate demo, and a
flying aircraft beats a clever one in a box.

---

## 3. What the MEC computes, and why it is not on the Pi

The Pi batches raw `scan` and `gas` messages at 5 Hz to `POST /ingest` and
polls `GET /analysis` at 1 Hz. **The dashboard renders only what comes
back.** Every number on screen is MEC output.

| # | Computed at the MEC | Why it matters |
|---|---|---|
| 1 | **Point cloud reconstruction** — reject slices banked past 12°, yaw-stabilise the rest, stack by altitude | A banked scan is a tilted plane, not a horizontal section. Above 12° the projection error at 4 m exceeds the sensor's own resolution. |
| 2 | **Hazard classification** — every point labelled clear / restricted / unsafe from the local opposing clearance | This is the colour on the 3D map. The drone never computes it. |
| 3 | **Convergence** — cross-section area regressed against height | Negative slope = the opening is closing as you go up. Roof convergence. −8 %/m warn, −18 %/m critical. |
| 4 | **Surface roughness** — residual scatter per bearing | One bearing scattering far more than its neighbours is a spall or a fallen block. 8 cm warn, 18 cm critical. |
| 5 | **Clearance** — the narrowest opposing pair | The tightest place a person with equipment gets through. 1.20 m warn, 0.80 m critical. |
| 6 | **Gas verdict with trend** | ppm against LEL-referenced limits, *plus* a rate term: rising fast enough to cross the alarm within 2 minutes is treated as already there. |
| 7 | **Combined verdict** | The **worse** of structural and gas, never the average. Perfect geometry plus 20 % LEL methane is not "half safe". |

**Be honest about the compute.** This is a few hundred milliseconds of
numpy over a few kB. A Pi could run it. What the MEC placement buys is not
horsepower — it is that the traffic never leaves the operator's network:
drone → Pi → gNodeB → UPF → MEC, and stops. Single-digit millisecond round
trip instead of the 40–80 ms a cloud region costs, and no public internet
in the path.

Say that yourself before someone asks. *"At this scale the MEC is
architectural rather than necessary — what it buys is the shape that
scales: twenty aircraft across four sites, one analytics service, one place
to change a threshold."*

### Running it

```bash
pip install fastapi uvicorn numpy
python3 mec/mec_server.py --port 8100
```

On the Pi, point the ground station at it:

```bash
GEONETRA_MEC=http://<mec-ip>:8100 python3 gs_server.py
# or, in the systemd unit:
#   Environment=GEONETRA_MEC=http://<mec-ip>:8100
```

The header chip shows **MEC ⟨latency⟩ ms** live. That number is the
demonstration.

---

## 4. The network — and one thing you need to check

You said everything joins your **mobile hotspot**. Two consequences, and
you should know both before the panel does.

### (a) Most phone hotspots are 2.4 GHz only

If the C5s join a 2.4 GHz hotspot, **the 5 GHz link that justifies those
boards is gone** — everything is on the band the camera already occupies.

Check on the Pi:

```bash
iw dev wlan0 link          # look at "freq"
```

`24xx` is 2.4 GHz. `5xxx` is 5 GHz. Many Android phones have a band
setting under Hotspot → AP Band; set it to 5 GHz if it's there.

**If your hotspot is 2.4 GHz only**, the honest options are:
- Bring a cheap dual-band router for the drone links, phone hotspot only
  for the Pi's uplink. This is the RUTX50 role and it's what I'd do.
- Or say plainly: *"today both links are on 2.4 GHz because the hotspot is
  single-band; the C5 hardware and firmware are on 5 GHz and here is the
  channel it reports when a dual-band AP is available."* The firmware
  prints its band on boot — show that.

### (b) A server reached over the public internet is not a MEC

If the Pi reaches your analytics box across the open internet, it is a
**cloud server**, not a MEC. A real MEC does *local breakout at the UPF* —
traffic exits inside the operator's network and never transits the
internet. A consumer SIM will not route to it.

Three honest positions, pick the one that's true on the day:

| Setup | What you may call it |
|---|---|
| SIM on the KIIT lab's private network, analytics adjacent to their UPF | **MEC.** Genuinely. |
| Analytics on a laptop on the same hotspot as the Pi | **Edge server, one hop away.** Still lets you measure and defend the locality argument. |
| Analytics on a public VPS | **Cloud.** Say cloud. |

The strongest move either way: **measure both.** Run `ping` to your
analytics host and to a public cloud region over the same 5G link, and put
the two numbers on screen. *"4 ms here, 48 ms there, and this decision is
whether a person walks into a mine."* That is a real, defensible 5G result
regardless of which rung you land on.

### Addresses on the hotspot

Everything gets DHCP from the phone. The pieces find each other:
- the C5 broadcasts until the Pi answers, then unicasts
- the camera reports its own IP; the dashboard points at it directly
- the node learns the Pi's address from the first command it receives

Nothing needs a static IP. Find the Pi with `hostname -I` or
`kiit-geonetra.local`.

---

## 5. The dashboard

Single screen, no scrolling, Arial throughout.

| Panel | Source |
|---|---|
| **3D map** with clear / restricted / unsafe colouring | MEC `cloud` + `cloud_class` |
| **Verdict banner** | MEC combined verdict |
| **Live video** | camera's own MJPEG server, straight to the browser — never through the Pi |
| **Atmosphere** | MEC gas verdict and trend, not raw ppm |
| **Range** | drone → ground station, drone → nearest node, both with error bars |
| **Findings** | MEC findings, worst first |
| **E-STOP** | cuts the motors; the pilot's switch is the normal disarm |

Drag the 3D map to rotate it; double-click to resume auto-rotation.

### Rehearse it tonight, no hardware

```bash
python3 mec/mec_server.py --port 8100                  # terminal 1
cd groundstation
GEONETRA_MEC=http://127.0.0.1:8100 python3 gs_server.py  # terminal 2
python3 sim_two.py --hazard --nodes 2                    # terminal 3
```

`--hazard` narrows the section above 0.55 m so the MEC finds a real
clearance violation and colours it. Open `http://localhost:8000/`. You
should see a room in green with an amber/red pinch, `DO NOT ENTER`, and
three findings.

Add `--gas-event` to ramp methane through the alarm and watch the verdict
change and the trend term fire.

---

## 6. Demo script, six minutes

1. **Dashboard up, nothing flying.** "Every number you're about to see is
   computed at the edge, not on the drone. The drone measures; the MEC
   decides."
2. **Pilot arms and lifts to about a metre.** Point out the state field
   going ARMED and the RC link indicator.
3. **The cloud builds as it climbs.** "That sweep is the survey — the
   climb and the descent are the altitude sweep, not a separate manoeuvre."
4. **Walk someone toward the aircraft.** Nearest-obstacle falls, the
   on-board reflex is independent of the network.
5. **Lighter held unlit near the MQ-4.** CH₄ climbs, the trend term fires,
   the verdict changes. "It didn't wait for the threshold — it saw the
   rate."
6. **Pilot lands and disarms.** Mention the failsafe: switch the
   transmitter off and the motors stop within 250 ms - and that you tested
   exactly that on the bench.
7. **The MEC latency chip.** Compare with a cloud ping. Close on the
   locality argument.

### Say these before you are asked

- **The drone links are Wi-Fi. The 5G hop is the Pi's uplink.** Different
  things; conflating them in front of telecom engineers is the fastest way
  to lose the room.
- **The aircraft is flown manually.** There is no autonomy in this demo.
  The ESP32 stabilises; the pilot commands. What is autonomous is the
  *analysis*, and that runs at the MEC.
- **No horizontal position sensor on the aircraft.** IMU, baro and a
  downward ToF give attitude and altitude. Position comes from the mesh
  nodes, with an error bar.
- **This is not a load assessment.** No material data, no support geometry,
  no strain. Geometry and atmosphere only — that scope travels with the
  verdict so it can't be dropped when someone screenshots the dashboard.
