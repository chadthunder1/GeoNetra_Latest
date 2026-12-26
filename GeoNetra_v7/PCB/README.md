# GeoNetra A2 | Wall node bench prototype

This revision replaces the A1 board and firmware together. Keep A1 Gerbers separate. The carrier requires external modules, short cables, a retained trip loop and a two-channel airflow fixture. No autonomous flight code is included. This is an experimental instrument for nonhazardous indoor tests only. It cannot establish safe mine entry, gas concentration or structural integrity.

## Open and build

1. Open GeoNetra.kicad_pro in KiCad 10. Check Build/Assembly.pdf, Schematic.pdf, BOM.csv and the purchased packages. Only the bare PCB is rendered in Board.png. Verify the custom ESP32-C5-WROOM-1 footprint, U2 wide SS package, switch pattern and connector polarity with actual parts. Symbols use passive pin types, so ERC cannot detect all electrical mistakes.
2. The carrier measures 70 × 42 mm with 2.7 mm mounting holes on a 63 × 35 mm pattern. Allow another 6.5 mm beyond the top for the antenna, with no metal or cable near it. Proposed stack is 1.6 mm FR-4, four copper layers with top signals/5 V, GND, 3.3 V and bottom signals. Use reflow for U1 and the exposed pad. Build/Gerbers.zip has copper, masks, outlines, silk and separate plated and non-plated drills. Paste is separate. Review the CAM output and fabricator DFM before a prototype order. Position data uses library origins. Check offsets, especially U1, before machine placement.
3. Open ../node_c5/node_c5.ino with all accompanying files present. Use Arduino-ESP32 3.3.x with ESP32C5 Dev Module, UART0, USB CDC at boot disabled and matching module flash size. No third-party Arduino libraries are required. Prototype code has only been compiled against desktop mocks. Compile for your C5 before ordering. Set AP_PASS and UP_PASS in Node.cpp or leave both placeholders for UART-only bench mode. Configure UP_SSID, GS_IP_STATIC, NODE_ID, AP_SSID and a supported AP channel. Use a private test network. Commands are unauthenticated. Replace the old credentials if shared.
4. With power disconnected, check shorts and polarity. J1 pin 1 regulated 5 V, pin 2 GND. Use a current-limited supply and verify 3.3 V before connecting modules. There is no input protection or backup supply. J2 pins 1–3 are GND, TX and RX. Cross TX/RX to a 3.3 V logic USB-UART adapter. Leave adapter VCC disconnected. Hold BOOT, tap RESET and release BOOT. Flash and open 115200 baud with newline.
5. Run INFO, then follow the tests below. Do not use mine air, combustible gas, toxic gas or exposed spinning rotors. Start with a guarded fan and clean air.

## Harness and pin map

| Port | Device | Wiring |
|---|---|---|
| J3, J4 | SEN0565 CH4 and SEN0564 CO | 5 V, GND, AO in pin order. GPIO1 and GPIO4 read 0.4 × loaded output. Raw ADC mV only. |
| J5 | MB85RC256V 32 KiB I2C FRAM | 0x50, A0–A2 and WP low. Dedicated memory, previous contents can be overwritten. |
| J6 | LIS3DH breakout rigidly fixed to node | 0x19, CS and SA0 high. |
| J7 | Sensirion SDP810-500Pa | 0x25, sample channel. |
| J8 | Sensirion SDP811-500Pa | 0x26, unobstructed reference. Two identical 0x25 parts conflict. |
| J9 | External retained breakaway loop | Pin 1 GPIO0, pin 2 ground. Normally closed. No applied voltage. |
| R14/R15/C8 | 5 V rail monitor | GPIO5, 15k/10k, 100 nF. Check ADC scale against a meter. |
| U2 | W25Q64JV | CS10, CLK6, MOSI8, MISO9. CS held high. Reserved for later bulk storage. |

J5–J8 use **3.3 V, ground, SDA GPIO23, SCL GPIO24** in pin order. JST PH 2 mm is a custom harness here. Match by signal, never cable colour. Use 3.3 V-compatible modules with local decoupling. Keep leads short. The board has 4.7k pull-ups. Check combined pull-ups if modules include them. All share one bus. A short can disable the recorder as well as the sensors.

## Bench trials and commands

- **Survey**. Keep the module still and the trip circuit closed. Type SURVEY 8.0 for a verified position 8 m from the portal. Enter the actual value after independent measurement. Every reboot withholds the anchor until a new local survey. During normal operation a sampled acceleration over 2.5 g, a sustained gravity-vector change above 350 mg for 15 polls, lost IMU or open trip invalidates it. Verify INFO and UDP reports show invalid while relaying continues. A level translation or short impact may escape detection. Drone inspection can inform the operator but cannot automatically restore a position.
- **Power-off displacement**. For a simple retained loop, short the two J9 cable wires together at a removable inline contact. Secure opposite sides to the wall fixture and enclosure so separation pulls the inline contact apart without stressing J9. Leave the contact disconnected until inspection. Power down, separate the fixture, restart and check trip=1. The open loop records a separation indication, not its exact time or cause. Reconnect only after inspection, then SURVEY again. A spring-return button alone cannot retain a power-off event.
- **Black box**. Leave running for 2 minutes then open J9. Check post counts down to zero and the record number stops. DUMP prints CSV over UART and temporarily occupies the main loop. Save the output. After physical inspection, SURVEY and then REARM to permit overwriting again. A frozen recorder retains the first incident and misses subsequent ones. A2 uses 512 FRAM slots of 64 bytes with CRC32 and a final commit byte. It saves 60 more records after the first trigger. Armed post=65535. The last in-progress write may be lost. A disconnected FRAM requires reconnection and reboot. The 120-packet network queue remains separate and volatile.
- **Pressure fixture**. Use two matched, parallel air paths facing the same airflow. In one path place the filter under test upstream of a fixed flow restriction. Use the other path with a known clean filter and identical restriction. Connect each sensor across its respective fixed restriction, positive upstream and negative downstream. A static pressure tap in a sealed chamber will not measure sustained flow. Keep the test stream away from exposed gas sensor elements. Check near-zero offsets at rest. Verify the reference path separately.
- **Baseline and inspection**. With steady clean airflow and both filters clean send BASE locally. Maintain flow for four seconds. Require the Baseline saved message. Repeat at the same geometry with TEST or send N1:VENTTEST to UDP 9001 from the configured gateway. The operator or drone controller supplies the stimulus externally. Firmware does not command a drone. Test unobstructed, partially covered, fully covered and fan-off cases. A valid window needs 50 paired CRC-checked readings after settling with reference at least 5 Pa. The response is sum of sample pressure divided by sum of reference pressure, normalized to the saved clean ratio. Provisional cutoffs are 0.30 and 0.70. Above 1.40, weak reference or missing baseline gives inconclusive. A blocked reference or changed geometry can mislead the comparison. Recalibrate and measure errors before interpreting. This does not test chemical sensitivity.
- **Adaptive mode**. With a calibrated adjustable lab supply and meter compare 5.00 V and 4.80 V at J1 under load. Below estimated 4.85 V, pressure tests stop, reports/pings slow to 5 s, reconnect interval increases to 30 s and armed logging slows to 5 s. Above 4.95 V regular timing resumes. Post-trigger capture stays at 1 s. Gas modules and AP stay powered. Voltage is a sag indicator, not battery state. Measure current savings. Software cannot catch abrupt power removal reliably.

## Dashboard migration

UDP 9000 reports and UDP 9001 commands remain. Use chain=null and peers=[] as unavailable. Never reuse a cached position when a2.anchor is zero. Sort offline reports by boot and ms, scoped by node ID. A2 uses local boot counter and uptime, not UTC. Accept packets up to 1280 bytes. UDP success is not delivery confirmation. Existing CAL1M, SETN, STATUS, FLUSH and CLEARBUF remain. CLEARBUF affects only RAM. Inspect INFO locally for setup.

DUMP flags bits 0–3 mean valid position, working IMU, low voltage and trip. Event codes 0–10 mean periodic, boot, trip, shock, tilt, IMU loss, survey, sag, restored supply, inspection and rearm. Stored chain is the last configured value and is only valid when bit 0 is set. Epoch increments on survey. Vent states 0–5 mean unknown, normal response, suspected restriction, strong restriction, inconclusive and running. Vent is the latest diagnostic result, not a continuously measured state. Ignore gas readings during airflow testing and until recovery. Do not infer ppm.

## Verification boundary

Run sh ../node_tests/run.sh with Linux, g++ and Python 3. Mock tests exercise firmware logic, not timing, pin voltages or Arduino ABI. KiCad reports are in Build. No actual ESP32 build, physical validation, hazardous-area approval or autonomous flight testing has been performed. 
Standard KiCad footprints are from the KiCad library contributors under CC BY-SA 4.0 with library exception, https://www.kicad.org/libraries/license/ .

- https://documentation.espressif.com/esp32-c5-wroom-1_wroom-1u_datasheet_en.pdf
- https://sensirion.com/media/documents/90500156/6167E43B/Sensirion_Differential_Pressure_Datasheet_SDP8xx_Digital.pdf
- https://cdn-shop.adafruit.com/datasheets/1895_datasheet.pdf
- https://www.st.com/en/mems-and-sensors/lis3dh.html
