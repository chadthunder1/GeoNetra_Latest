# GeoNetra — 5G slicing, and what is left to do

Two documents in one. Part A teaches you enough 5G to implement Upgrade #1
and defend it. Part B is the schedule from where you are now to submission.

---

# PART A — 5G from zero, then network slicing

## A1. What a mobile network is actually made of

Three pieces, and everything else is detail.

```
  YOUR DEVICE            THE RADIO NETWORK          THE CORE NETWORK
  ┌──────────┐           ┌──────────────┐          ┌──────────────────┐
  │    UE    │◄─ radio ─►│   gNodeB     │◄────────►│   5GC            │
  │ (RUTX50) │           │ (base station)│         │ AMF UPF SMF ...  │
  └──────────┘           └──────────────┘          └────────┬─────────┘
                                                            │
                                                    internet / MEC
```

**UE** — User Equipment. Anything with a SIM. Your RUTX50 is a UE, exactly
like a phone.

**gNodeB** — the 5G base station. "gNB" in the literature. It owns the radio.

**5GC** — the 5G Core. A set of software functions. Only three matter to you:

| Function | What it does |
|---|---|
| **AMF** | Access and Mobility Management. Handles registration — "this SIM is allowed on, here is who you are." |
| **SMF** | Session Management. Decides what kind of data connection you get. |
| **UPF** | User Plane Function. **The one that actually carries your packets.** Where you put the UPF is where your traffic exits to the internet. |

That last line is the whole MEC argument. Put the UPF in a datacentre in
Mumbai and your packets go to Mumbai. Put the UPF at KIIT and your packets
never leave campus. Same network, different placement, 40 ms difference.

## A2. What "5G" promises — the three service classes

3GPP defines three usage scenarios. This is the single most useful thing to
know, because every 5G project is really claiming one of them.

| Class | Full name | Optimised for | Typical target | Example |
|---|---|---|---|---|
| **eMBB** | enhanced Mobile Broadband | **throughput** | hundreds of Mbit/s | video streaming, AR |
| **URLLC** | Ultra-Reliable Low-Latency Communication | **latency and reliability** | 1 ms, 99.999 % | factory robots, remote surgery |
| **mMTC** | massive Machine-Type Communication | **device density** | 10⁶ devices/km² | sensor fields, meters |

These pull against each other. Guaranteeing 1 ms means reserving radio
resources and keeping queues short, which costs throughput. Maximising
throughput means deep buffers, which costs latency. **You cannot have both
at once on the same connection** — and that tension is exactly what slicing
exists to solve.

Look at the winners' document again with this lens. The crime-scene project
said "URLLC." GreenHeart said "Ultra-Low Latency (1ms)" and "Massive IoT
Connectivity." They were naming service classes. That is what a DoT panel
listens for.

## A3. Network slicing — the actual idea

**One physical network. Several logical networks on top of it, each with its
own performance guarantee.**

The analogy that holds up: a motorway with an ambulance lane. Same tarmac,
same bridges, but one lane is reserved and policed so an ambulance gets a
guaranteed journey time even when the other lanes are jammed. The lanes are
not separate roads — they are *logically* separated with enforced rules.

```
                        ┌─────────── SLICE 1: URLLC ───────────┐
                        │  small packets, reserved resources,   │
   ┌────────┐           │  short queues, high priority          │
   │        │──PDU 1───►└──────────────────────────────────────►│ MEC
   │   UE   │                                                    │
   │        │──PDU 2───►┌─────────── SLICE 2: eMBB ────────────┐│
   └────────┘           │  large packets, best effort,          ││
                        │  deep buffers, high throughput        │└► internet
                        └───────────────────────────────────────┘

        ONE radio. ONE SIM. ONE gNodeB. TWO independent behaviours.
```

### How a slice is named

Each slice has an identifier called **S-NSSAI**, made of two parts:

- **SST** (Slice/Service Type) — 1 byte. Standardised values:
  `1 = eMBB`, `2 = URLLC`, `3 = mMTC`, `4 = V2X`
- **SD** (Slice Differentiator) — optional 3 bytes, lets an operator run
  several slices of the same type (e.g. "URLLC for Mine A" vs "URLLC for
  Mine B")

So a URLLC slice for your project might be `SST=2, SD=0x000001`.

### How your device gets onto one

1. The SIM is **provisioned** with the slices it's allowed to use.
2. At registration the UE sends a **Requested NSSAI** — "I'd like these
   slices." The AMF replies with an **Allowed NSSAI**.
3. For each slice the UE establishes a **PDU session** — a data connection.
   Each PDU session gets its own IP address and, at the OS level, its own
   network interface.
4. Inside a PDU session, individual flows get a **5QI** (5G QoS Identifier)
   — a number that tells the network how to treat those packets. 5QI 1 is
   conversational voice, 5QI 82–85 are the low-latency ones.

**The practical upshot for you:** two slices means your Pi sees **two network
interfaces with two IP addresses**. You route telemetry out of one and video
out of the other. That's it. That's the implementation.

## A4. Why this fits GeoNetra better than any other entrant

You already made this argument — you just made it about Wi-Fi.

Your own link-budget analysis says:

> Video is high-bandwidth and loss-tolerant; control is low-bandwidth and
> loss-intolerant. Putting them on the same channel means the video starves
> the control link exactly when things get busy.

**That is the textbook justification for network slicing**, stated in your own
words, from your own measurements. Right now you solve it by using two Wi-Fi
bands — a hardware workaround. Solving it with two slices is the same insight
expressed in the network's own vocabulary.

The pitch becomes:

> *We measured that our video needs 1.2 Mbit/s and tolerates loss, while our
> gas and structural telemetry is 40 kbit/s and cannot be late — a person
> decides whether to enter a mine based on it. So we requested two slices: a
> URLLC slice carrying safety telemetry to a MEC-hosted analytics service,
> and an eMBB slice carrying video. Here is the latency of each, live, under
> load.*

No other project in that winners' document demonstrated two slices.

---

## A5. How to actually implement it — the fallback ladder

Campus 5G labs vary enormously in what they expose. **Work down this ladder
and stop at the first rung you can actually get.** Every rung is a real
improvement on what you have now.

### Rung 1 — True slicing (best; ask for this first)

Email the KIIT 5G Lab and ask, in these words:

> Does the testbed support **network slicing with multiple S-NSSAIs**, and
> can our SIM be provisioned with two — one URLLC (SST=2) and one eMBB
> (SST=1)? We need to establish two simultaneous PDU sessions and measure
> each independently.
>
> Separately: is the **UPF hosted locally** on campus, and can we run our
> analytics container adjacent to it for local breakout?

On the RUTX50 this becomes two **mobile data profiles** (Teltonika calls them
APN profiles) — one per DNN/slice — with multi-APN enabled. The Pi then sees
two routes.

### Rung 2 — Two APNs / DNNs with different QoS (very commonly available)

Even without formal slicing, most cores can give you **two Data Network
Names** with different QoS profiles. Functionally you get the same
demonstration: two PDU sessions, two IPs, different treatment.

```bash
# On the Pi, once two interfaces exist (say wwan0 = URLLC, wwan1 = eMBB)
sudo ip rule add from <urllc-ip> table 100
sudo ip route add default dev wwan0 table 100
sudo ip rule add from <embb-ip>  table 200
sudo ip route add default dev wwan1 table 200
```

Then bind your telemetry socket to the URLLC IP and let video use the other.

### Rung 3 — QoS flows in one session, marked with DSCP

One PDU session, but you mark packets so the network can differentiate.
DSCP 46 (Expedited Forwarding) for telemetry, DSCP 0 for video. Many cores
map DSCP to 5QI.

```python
# in gs_server.py, on the MEC-facing socket
sock.setsockopt(socket.IPPROTO_IP, socket.IP_TOS, 0xB8)   # DSCP 46 (EF)
```

One line. Do this regardless of which rung you land on — it costs nothing and
it's the correct thing to do.

### Rung 4 — Measure and prove MEC locality (do this no matter what)

Even with no slicing at all, this is a real 5G result and takes an afternoon:

```bash
# latency to the campus MEC
ping -c 100 <mec-ip> | tail -3
# latency to a public cloud region, over the same 5G link
ping -c 100 <cloud-ip> | tail -3
```

Put both numbers on the dashboard, live, side by side. *"Our analytics runs
at 4 ms because the UPF is on campus; the same service in a cloud region is
48 ms — and this decision is about whether a person walks into a mine."*

That is a measured, defensible 5G claim. It is strictly stronger than
anything you can say today.

### What to build on the dashboard

A "5G" panel showing, live:

| Field | Where it comes from |
|---|---|
| Slice in use (S-NSSAI or APN) | modem AT command / RUTX50 status API |
| RSRP / RSRQ / SINR | `AT+QENG="servingcell"` or the router API |
| Latency to MEC | ping from the Pi, 1 Hz |
| Latency to cloud | ping from the Pi, 1 Hz |
| Telemetry path | which interface the socket is bound to |
| Video path | which interface the camera stream uses |

Then, during the demo: **saturate the eMBB slice** (start a big upload) and
show that MEC telemetry latency does not move. That is the money shot. It is
the visible, physical proof that slicing did something.

---

# PART B — What is left, and in what order

## B0. The thing to decide first — read this before anything else

**Update: the firmware now contains a flight controller.** You decided to
fly the demo manually on an FS-i6 with the ESP32-S3 doing the stabilising,
and section 10b of `drone_fc_s3.ino` implements exactly that: iBUS receiver,
complementary-filter attitude estimator, cascaded angle/rate PID at 500 Hz
on a dedicated core, X-quad mixer, arming interlocks and a 250 ms RC
failsafe.

Be clear-eyed about what that means. It is honest, careful code, and it is
still code that has never flown. The bring-up ladder and the polarity check
in `DEMO_SETUP.md` are not ceremony — a reversed mixer sign is positive
feedback, and the aircraft flips on takeoff every single time.

**The fallback is one line.** `#define FLIGHT FC_NONE` hands stabilisation
back to a commercial flight controller — a ~₹1,500 F405 running INAV or
Betaflight, with the FS-iA6B plugged into it instead of into us. The S3
returns to being the sensor and telemetry computer. Nothing else in the
system changes: the MEC, the dashboard and the node mesh neither know nor
care what is holding the aircraft level.

Keep that option live until you have flown. A flying aircraft beats a
clever one in a box, and either answer is defensible in the room:

> *We wrote the stabilisation loop ourselves, because we wanted to
> understand the whole stack — but the novelty of this project is in the
> sensing, the mesh and the network layer, and we kept a proven flight
> stack as the fallback so that a tuning problem could never cost us the
> demonstration.*

Nobody on a DoT panel will penalise that. Several will respect it.

## B1. Flight bring-up — in this order, no skipping

Each step gates the next. Do not compress them.

```
[ ] 1. PROPS OFF. Motor test. Confirm M1..M4 map to the right arms.
[ ] 2. PROPS OFF. Confirm each motor's DIRECTION. Swap any two motor
       wires to reverse. M1 CCW, M2 CW, M3 CW, M4 CCW.
[ ] 3. Fit props with the correct handedness. CW props on CW motors.
       This is the classic first-flight flip.
[ ] 4. CG check. Balance the airframe on two fingers under the arms.
       Nose-heavy with a camera is normal; correct it with battery position.
[ ] 5. Radio/failsafe check, on the bench, props off. Confirm that loss of
       link cuts the motors, not holds them.
[ ] 6. TETHERED or nets. First spin-up at low throttle, held down.
       Confirm it wants to rise level, not tip.
[ ] 7. First hover: outdoors on grass or indoors over a mat, 0.3 m, 10 s,
       hand on the kill switch. Nobody within 3 m.
[ ] 8. Altitude hold tuning. Then hover 0.6 m for 30 s.
[ ] 9. Payload on. Re-check CG, re-check hover throttle.
       If hover sits above 65 % throttle you are underpowered — remove
       mass, do not fly anyway.
[ ] 10. Endurance: time a full hover to 20 % battery. That is your real
        mission budget, not the spec sheet.
```

**Safety, non-negotiable:** eye protection, props off for every bench test, a
physical kill switch within reach, and nobody downrange. A 5" prop at hover
RPM removes flesh.

## B2. LiDAR mounting — the step that decides whether the scan is usable

The X2 scans a horizontal plane. **If that plane intersects the propeller
disc, the reflex sees your own props as a wall at 90 mm and the aircraft
refuses to move.**

- Clear the props by **at least 40 mm**, above or below.
- Below is usually easier and keeps the CG low; move the downward VL53L0X
  aside first.
- Orient the **cable exit toward the tail**, then 0° is the nose.
- Verify before flying: box 1 m off the nose, confirm the dashboard's forward
  sector reads ≈ 1.00 m.

## B3. Node deployment

You now have `node_c5.ino`. To bring the mesh up:

```
[ ] Flash N1 with NODE_ID "N1", AP_SSID "GEONETRA_N1", NODE_CHAINAGE set
    to its real distance from the portal in metres.
[ ] Point the drone's C5 at GEONETRA_N1 instead of the router
    (change UP/AP_SSID in drone_link_c5.ino).
[ ] Bring N1 up, confirm it prints "band 5GHz" and joins upstream.
[ ] Put the aircraft at EXACTLY 1 metre from N1, press "Calibrate 1 m".
    Everything downstream is a ratio to this number.
[ ] Walk the aircraft to a known 5 m and 10 m. If the reported distance is
    consistently long or short, adjust n with SETN until it tracks.
    Tunnel n is often BELOW 2 (waveguide); open room is 2.5-3.
[ ] Add N2 on a DIFFERENT channel (40 or 44). Two nodes turns a radius
    into a position.
[ ] Demo the store-and-forward: unplug N2's uplink mid-flight, watch the
    buffer count climb on the dashboard, plug it back in, watch it flush.
```

That last one is worth rehearsing until it's smooth. It is the single most
persuasive thing you can show about why a mesh beats a repeater.

## B4. The 5G work (Part A above)

```
[ ] Email the 5G Lab this week — provisioning takes longer than you think.
[ ] Whatever rung you land on, add the DSCP marking. One line.
[ ] Build the 5G panel: RSRP/SINR, MEC latency, cloud latency.
[ ] Rehearse the load test: saturate eMBB, show URLLC latency unmoved.
```

**Start the email now.** Everything else on this list you control; this one
depends on someone else's calendar.

## B5. Submission materials — do not leave these to the end

The winners' document is unambiguous about what scores.

```
[ ] Letter of interest from DGMS or a coal mine.
    Mahanadi Coalfields (Talcher/Angul) is ~150 km from campus.
    No other entrant had a user letter. This is your biggest differentiator.
[ ] Three numbers. Dig them out of DGMS annual statistics:
      - deaths/year from re-entry after roof falls
      - hours of production lost per stoppage
      - your cost per unit vs the alternative
[ ] Business Model Canvas. One page. GreenHeart got joint 2nd runner-up
    with a simpler build and one of these.
[ ] Regulatory slide: Ex ia intrinsic safety, DGMS approval path.
    Nobody else will have thought about deployment law.
[ ] A 90-second video of the whole chain working.
[ ] Rewrite the opening line. Lead with:
    "After a roof fall, nobody knows whether it is safe to go in.
     We answer that in 30 seconds, without sending a person."
```

## B6. Suggested order

| Week | Focus | Why this order |
|---|---|---|
| **Now** | Email the 5G Lab. Keep a commercial FC on hand as the fallback. | The lab has a lead time you don't control; the FC is your insurance. |
| **1** | Flight bring-up B1 steps 1–7. LiDAR mounting. | Nothing else matters if it doesn't fly. |
| **2** | Hover with payload, altitude hold, endurance. Node N1 calibration. | Payload changes the CG; do it before tuning. |
| **3** | Node N2, mesh demo, store-and-forward rehearsal. 5G rung whatever you got. | The mesh demo needs a flying aircraft to be convincing. |
| **4** | DGMS letter, numbers, BMC, video, rewrite the pitch. | Framing is the gap between you and the winner. |

## B7. What I would cut

You are carrying more than you need. Judges reward one crisp story.

- **The gas aircraft's flight.** Fly the LiDAR aircraft; bench the gas
  sensing. Two flying aircraft doubles the risk and adds little to the story.
- **FTM ranging.** Espressif's supported-target list still omits the C5, and
  there is an open unresolved bug. RSSI works and is honest. Skip it.
- **ORB-SLAM3 / visual SLAM.** Wrong sensor modality, wrong platform. If you
  want horizontal position, LiDAR scan matching on the Pi is the route — and
  the node mesh already gives you a chainage fix for free.

Cutting these buys you the week you need for B5, which is where the marks
actually are.
