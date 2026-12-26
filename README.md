# GeoNetra v7 — two-aircraft lab integration
Read V7.md for the recovery key, offline collection, sensor diagnostics and gas profile setup. All three features are covered there.

Start with simulation. This package contains experimental source, no flight-proven binary or tuned flight-controller parameters. Use an isolated nonhazardous lab. Keep propellers removed for integration. Never rely on this system for mine entry or a safety decision.

## First run on a Pi 4 or Linux laptop

From the extracted project root with Python 3.10+:

    python3 -m venv .venv
    . .venv/bin/activate
    python -m pip install -r requirements.txt
    GN_SIM=1 python groundstation/gs_server.py --port 8001

Open http://127.0.0.1:8001/ locally or substitute the Pi address. Select Autonomous, confirm and watch the leader and follower advance. Select Manual · Hover both. The requested mode changes to HOLD and the two reported positions should stop. Start again to finish the original segment. Restart the simulation for a new route. Simulation skips the flight socket and sensor UDP listener. It uses synthetic positions, raw samples and a synthetic scan. It is not an ArduPilot dynamics simulation.

The two deployment scripts copy just the Pi service to ~/geonetra with its Python dependencies. Run ./run_sim.sh from that folder. For a direct repository checkout use the commands above. Run the installer only in the deployed folder.

## What to open

- PCB/GeoNetra.kicad_pro and PCB/Build/ contain the A2 schematic, four-layer layout, BOM, assembly map, Gerbers, placement data and ERC/DRC reports. Follow PCB/README.md. A2 is the wall node only. Do not wire an aircraft as a wall node.
- node_c5/node_c5.ino, Node.cpp and Hardware.h implement the wall node. Preserve its folder name. The two aircraft use drone_link_c5 instead.
- drone_link_c5/config.h configures two separate builds of the same sketch. drone_cam/drone_cam.ino is the leader's dedicated camera firmware.
- groundstation/formation.py controls the restricted route. gs_server.py and dashboard.html share the existing web and payload protocol. mec/mec_server.py handles registered geometry and gas telemetry.
- archive_v5 holds historical material and the retired S3 controller. Its wiring, flight procedures, credentials, pinouts, demo instructions, reports and paper are historical only. Do not flash the S3 code. Retain your original ZIP as the unmodified source.

## Wiring and flight-controller preparation

Use ArduCopter for the Holybro Kakute H7 V1.5 with the KakuteH7 target. Identify the actual IMU and use supported firmware. Verify board revision, motor order and the exact 4-in-1 BLHeli ESC wiring from its own diagram. Never assume two matching ESC connectors have matching pin order. Motor mixing, RC, arming, battery monitoring, failsafes, attitude and altitude control live on the Kakute. No ESC is driven by a C5. Use separately rated regulated peripheral power and common ground. Check signal levels and regulator current before connecting.

| Connection | LiDAR leader | Gas follower |
|---|---|---|
| ArduPilot system ID | 1 | 2 |
| C5 role | LEADER 1 | LEADER 0 |
| UART1 T1 / R1 | T1 to GPIO4 RX, R1 to GPIO5 TX | Same |
| Ground clearance | VL53L0X down, FC I2C | Same |
| Payload | X2 TX to C5 GPIO6 UART0 RX at 115200 | MQ-4 AO to GPIO1, MQ-7 AO to GPIO6 |
| Camera | Separate AI Thinker ESP32-CAM | None |
| Address via DHCP reservation | 192.168.50.11 | 192.168.50.12 |

The supplied spelling vl5310x is interpreted as VL53L0X. Check markings first. Set SERIAL1_PROTOCOL=2 for MAVLink 2 and SERIAL1_BAUD=115. Match SYSID_THISMAV or the equivalent system ID on your Copter release. Use the ArduPilot VL53L0X setup guide, downward orientation, correct landing clearance and verified working range. Check the FC sends HEARTBEAT, LOCAL_POSITION_NED, ATTITUDE, EKF_STATUS_REPORT and downward DISTANCE_SENSOR. The C5 requests the four data streams individually at 10 Hz. No live outputs without valid incoming data. Confirm FC accepts external targets only under the intended pilot mode and test independent receiver, loss-of-position, battery and link failsafes. The companion never arms, takes off, changes mode or lands.

**Additional positioning is essential.** Both FCs must provide a surveyed, shared local NED frame, including common origin, scale, vertical datum and yaw. For example, use an external motion capture system feeding each EKF with its own tracked pose. External localisation hardware and its pose provider are outside this release. Two independent zeroed origins, RSSI and downward ranging cannot supply relative position. Do not enable position output on these alone. Compare reported positions against independently measured points. Check there is a 2 m difference in north coordinate at the starting marks. Establish the same origin after each reset. A valid EKF flag alone does not prove frame alignment.

X2 data must be 115200 8N1 with 3.3 V compatible logic and a properly powered spinning motor. Check model/baud, motor-enable wiring, angular sign and FORWARD_BIN on measured targets. UART0 is reassigned to X2 RX during runtime. Keep debug logging off and verify the selected C5 board's UART routing. MQ inputs each require an external 15 kΩ top / 10 kΩ bottom divider with 100 nF across the bottom resistor. 5 V AO becomes 2 V at the ADC. Use the specific MQ-7 variant's external timed heater driver. Firmware does not drive a heater or infer ppm. ADC samples are raw and not phase-qualified. Never connect a 5 V output directly to C5 GPIO.

## Build

Install Arduino-ESP32 3.3.x with ESP32C5 Dev Module and AI Thinker ESP32-CAM support. Obtain a local checkout of https://github.com/mavlink/c_library_v2 and supply its root include directory. Keep the checkout path free of spaces for the CLI script. Use Arduino CLI on Linux:

    export MAVLINK_ROOT="$HOME/c_library_v2"
    bash tools/build_firmware.sh

This builds both roles, the wall node and camera under firmware_build. For Arduino IDE provide ardupilotmega/mavlink.h and its sibling MAVLink directories under a library src directory. Set LEADER separately before compiling each C5. No embedded target build has been verified here. Check the UART pin availability on the actual dev boards. Use UART0 for the wall node programmer, USB CDC on boot off. Read the PCB instructions for its external FRAM, pressure sensors, mount switch and operator survey.

## Network and bench monitoring

Use an isolated dual-band LAN without client isolation. All C5s join the 5 GHz side, the Pi is 192.168.50.4 over Ethernet or 5 GHz, and the ESP32-CAM joins the bridged 2.4 GHz side. Its MJPEG stream goes directly to the browser on TCP 81. Change the placeholder credentials in config.h, Node.cpp and drone_cam.ino. Match all addresses. The Pi's GN_LEADER and GN_FOLLOWER variables override the reserved aircraft addresses. Do not publish keys or use a shared public LAN.

Generate a new random 32-byte hex key locally (python -c 'import secrets; print(secrets.token_hex(32))'). Set the resulting same text in PAIR_KEY on both drones and GN_KEY on the Pi. Set a separate long GN_TOKEN for operator commands. The browser sends the token in an HTTP header. Use a trusted LAN and a secure tunnel or TLS for remote operation. Flight traffic on UDP 9010 uses HMAC, boot identifiers and echoed telemetry time. Payload UDP 9000, wall UDP 9001, camera and dashboard telemetry remain unauthenticated. Signed messages do not replace secure network setup. No public exposure.

    export GN_KEY='replace-with-your-shared-random-key'
    export GN_TOKEN='replace-with-a-separate-random-token'
    python groundstation/gs_server.py --port 8000

For an optional MEC host install the same Python dependencies and run python mec/mec_server.py --port 8100. Add --mec http://MEC_ADDRESS:8100 to the Pi command. The cloud uses N, E and negative down with approximate yaw projection. Highly banked or unlocated scans are rejected. This is not SLAM. Reset the session when changing origin. Sensor geometry is approximate. The ground station remains responsible for guidance during MEC outages.

Both C5s exchange signed position and readiness packets directly and check the separation envelope locally. Both require direct Pi connectivity. Wall-node forwarding of ordinary telemetry cannot substitute for this link. A2 node command examples are INFO, SURVEY 8.0, BASE, TEST and DUMP over UART. For a pressure test, supply the controlled external airflow described in PCB/README.md. A2 VENTTEST is available on the dashboard. Old buffered payloads are wrapped as history to prevent replay as current geometry or position. Position-invalid A2 nodes are excluded from ranging.

## Guidance limits and checks before any motor-powered evaluation

Live guidance is disabled in config.h and on the Pi. Validate the positioning source, MAVLink stream, sign conventions, RC overrides, stop response and all loss cases on the bench and with an independent flight simulator first. ENABLE_GUIDANCE=1 and GN_LIVE=1 are both required for position commands, along with credentials. In live mode the Pi sends a hold request by default when ready, even before AUTO. Pilot authority remains with the independent RC mode switch. If guidance is unavailable, dashboard hold cannot stop a vehicle in another mode.

1. Use simulated aircraft already airborne in Guided mode, facing local north, with the gas aircraft 2 m behind on the same line and at the same height. Require fresh peer, FC position, EKF, attitude and downward range. Verify each companion reports HOLD TARGET SENT and independently verify stable FC positions. This reports transmission, not a controller acknowledgement.
2. AUTO requests short local position steps along one surveyed 3 m straight segment, keeping starting down coordinates. It does not turn around corners or plan a route through an unknown mine. Nominal horizontal separation is 2 m. The Pi requires 1.55–2.55 m north separation, at most 0.35 m lateral difference, 0.30 m vertical difference, yaw within 12 degrees of north, 0.45–1.50 m ground clearance and speed at most 0.55 m/s. The last value is a trip threshold, not a speed limiter. Verify autopilot navigation tuning independently.
3. A fresh frontal scan in five sectors must indicate at least 1.5 m clearance. This is a stop gate only. It cannot cover the follower, vertical obstacles, unseen objects or moving hazards. No optical avoidance or protected airspace is implied.
4. Manual · Hover both cancels the route and latches each current local XYZ target once. This is position hold, not joystick steering. RC mode change takes precedence. To start a different segment restart the coordinator after ending the test.
5. Verify missing peer, interrupted ground link, inactive browser, obstruction, mode exit and estimator loss independently. Browser keepalive expires after 0.9 s. Direct peer data expires after 0.45 s and companion setpoint lease after 0.5 s. A healthy Guided companion requests hold on timeout. If the estimator, FC, UART or companion fails, hold cannot be guaranteed. ArduPilot may retain its last target. The companion does not implement a GCS heartbeat failsafe. Use the independent pilot and tested FC failsafes. A newly issued HOLD cannot undo a collision or guarantee simultaneous stopping.

## Tests and reference material

- python tests/test_system.py checks the planner, manual hold, invalid data, packet checks, A2 and MEC integration.
- bash tests/mock/run.sh compiles both C5 roles against stubs and tests the target latch and loss logic. It does not test actual MAVLink packing or radio libraries.
- sh node_tests/run.sh checks A2 with mocks. node tests/check_dashboard.js exercises the dashboard using a mock DOM and recorded simulation snapshot.
- https://docs.holybro.com/autopilot/kakute-h7-v1-v2-mini/kakute-h7-v1/supported-firmware
- https://ardupilot.org/copter/docs/common-holybro-kakuteh7.html
- https://ardupilot.org/copter/docs/common-vl53l0x-lidar.html
- https://ardupilot.org/copter/docs/common-non-gps-navigation-landing-page.html
- https://ardupilot.org/dev/docs/copter-commands-in-guided-mode.html
- python tests/loopback.py checks signed UDP with two local addresses. bash tests/api.sh checks the simulator over HTTP on port 8055.
