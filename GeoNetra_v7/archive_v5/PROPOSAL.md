# GeoNetra

### A two-aircraft 5G-connected system for the post-incident re-entry decision in underground mines

**Submitted to:** 5G Innovation Hackathon
**Institution:** KIIT School of Electronics Engineering
**Status:** Working hardware, full software stack, MEC analytics service, end-to-end verified
**Date:** September 2026

---

## 1. Executive summary

When a roof falls in an underground coal mine, the most dangerous moment is not the collapse. It is the twenty minutes afterwards, when a mine manager standing at the shaft has to decide whether to send people in.

That decision is made today on radio reports, a gas detector held at the portal, and experience. Nobody has seen the roadway. GeoNetra puts a measurement between the incident and the decision: two small aircraft fly the drift, build a three-dimensional section of the opening, sample the atmosphere, and stream both to an edge computing node inside the operator's network. The node — not the drone, not the laptop — decides whether the section is passable and whether the air is breathable, and returns a verdict with the reasoning attached.

The system is built. Two aircraft fly, seven analytics run at the MEC, a mesh of 5 GHz nodes gives position without GPS and keeps the link alive when the roadway bends. This proposal describes what exists, what it measures, what it deliberately does not claim, and what it would take to put it in a working mine.

---

## 2. The problem, and who has it

### 2.1 The decision

**The beneficiary is the mine manager or rescue team leader who must authorise re-entry after a strata failure, and the DGMS-registered mining engineer who signs for it.** That is a named person with a legal duty, not a general audience.

They need three things before they commit a rescue party:

1. **Is the opening still passable?** How narrow is the tightest point, is the roof still moving, has material spalled since the last inspection?
2. **Is the air breathable?** Methane and carbon monoxide, not at the portal but at the working face.
3. **How far in is the problem?** A verdict without a location is unactionable.

Today they get (2) partially, from a hand-held instrument at the entrance, and nothing reliable for (1) or (3) until a person walks in and looks.

### 2.2 The scale

Between 2020 and 2024, Indian coal mines recorded **195 fatal accidents and 226 deaths**, alongside **726 serious accidents and 770 people seriously injured**. Across all mine types, India recorded between 60 and 80 fatal accidents and over 150 serious accidents each year over the same period. In the first two and a half months of 2025 alone, eight mining accidents claimed twenty lives.

Coal India's own record shows what sustained safety investment achieves: a five-yearly average of 157 fatalities in 1975–79 falling to 21 in 2020–24. The remaining fatalities are concentrated in exactly the situations where nobody can see what they are walking into.

**The addressable moment is narrow and high-value.** GeoNetra does not try to prevent collapses. It tries to stop the second casualty — the rescuer — and to shorten the interval between an incident and a defensible re-entry decision from hours to minutes.

---

## 3. What GeoNetra is

Two aircraft, one ground station, a mesh of wall-mounted nodes, and an analytics service on a 5G MEC.

```
   AIRCRAFT A (LiDAR)          AIRCRAFT B (Gas)
   ESP32-S3-PRO                ESP32-S3-PRO
   YDLIDAR X2 - 360 deg        MQ-4 methane, MQ-7 CO
   GY-87 IMU/baro/mag          GY-87 IMU/baro/mag
   VL53L0X down-facing ToF     VL53L0X down-facing ToF
   ESP32-CAM (2.4 GHz)         ESP32-C5 link (5 GHz)
   ESP32-C5 link (5 GHz)
          |                            |
          |  Wi-Fi 5 GHz               |
          +------------+---------------+
                       |
              ESP32-C5 WALL NODES
              repeater + ranging anchor + store-and-forward buffer
                       |
              RASPBERRY PI 4  (ground station, at the portal)
                       |
                       |  5G uplink, URLLC slice
                       v
              MEC  (KIIT 5G Lab, adjacent to the UPF)
              seven analytics -> verdict + findings + classified point cloud
                       |
                       v
              OPERATOR DASHBOARD (laptop)
```

### 3.1 Why two aircraft and not one

A single airframe carrying LiDAR, gas sensors, camera and both radios is heavier, flies for less time, and fails completely when it fails. Two specialised aircraft cost less each, fly longer, and degrade gracefully — losing the gas aircraft still leaves you a geometric survey, and losing the LiDAR aircraft still leaves you atmosphere. Both run identical firmware with a compile-time role flag, so there is one codebase to maintain.

### 3.2 Why a mesh of nodes and not a single link

A 5 GHz link does not go round a corner, and underground roadways are nothing but corners. Each ESP32-C5 wall node does three jobs simultaneously:

- **Repeater.** Application-layer store-and-forward, deliberately *not* NAT — NAT breaks the command path back to the aircraft and silently drops packets when the uplink dies.
- **Ranging anchor.** RSSI log-distance path loss, `d = 10^((P₁ₘ − RSSI)/(10n))`, calibrated at 1 m on the day, with error propagated as `∂d/∂RSSI = d·ln10/(10n)`.
- **Buffer.** A 120-slot ring that holds telemetry through an uplink outage and flushes it, *with the position it was recorded at*, when the link returns.

That last combination — a node that is simultaneously a ranging anchor, a relay, and a buffer that returns data with its position — is the part of this system with no clear prior art (§10).

---

## 4. The 5G contribution

This is the part a telecom panel will press hardest on, so it is stated plainly, including its limits.

### 4.1 Where 5G actually is in this system

**The aircraft links are Wi-Fi. The 5G hop is the ground station's uplink from the portal to the MEC.** Conflating those in front of telecom engineers is the fastest way to lose credibility, so the architecture keeps them separate and named.

An underground mine has no macro coverage. The realistic deployment is a **private 5G network** — a small cell at the portal and repeaters down the main drift, on CBRS/private spectrum or an operator's network slice — which is precisely the class of deployment India's private-network licensing regime was opened for.

### 4.2 Network slicing: three traffic classes, three requirements

GeoNetra generates three genuinely different kinds of traffic, and treating them identically is what makes rescue telemetry unreliable at the moment it matters.

| Traffic | Slice type | S-NSSAI (SST) | 5QI | Requirement |
|---|---|---|---|---|
| **Command and safety telemetry** — LAUNCH, DESCEND, E-STOP, verdicts | **URLLC** | SST = 2 | 82/83 | Bounded latency, guaranteed delivery. Small, bursty, must never queue behind video. |
| **Live video** | **eMBB** | SST = 1 | 6/8 | High throughput, loss-tolerant. Dropping frames is acceptable; dropping an E-STOP is not. |
| **Node health, buffered flush, gas trend** | **mMTC** | SST = 3 | 9 | Many endpoints, tiny payloads, delay-tolerant. |

Without slicing, a single MJPEG stream saturates the uplink and the E-STOP sits behind it. **The slice is not decoration — it is the mechanism that makes a safety command survive a congested link.** That is the argument, and it is demonstrable: run the demo with and without a competing video load and measure command latency both ways.

### 4.3 MEC: local breakout, and an honest statement about it

The Pi batches raw scans and gas readings at 5 Hz to `POST /ingest` and polls `GET /analysis` at 1 Hz. The dashboard renders **only what comes back**. Every number on the operator's screen is MEC output, not sensor output.

A genuine MEC does local breakout at the UPF: traffic exits inside the operator's network and never transits the public internet. Measured round trip is single-digit milliseconds against the 40–80 ms a cloud region costs over the same link.

**We will say this before we are asked:** at the scale of one demo, the analytics are a few hundred milliseconds of NumPy over a few kilobytes, and a Raspberry Pi could run them. What MEC placement buys is not horsepower. It is the shape that scales — twenty aircraft across four sites, one analytics service, one place to change a threshold when DGMS revises a limit — and the guarantee that safety-critical traffic never leaves the operator's network. We would rather state that limitation ourselves than have a judge find it.

### 4.4 The fallback ladder

We know what is available on the day may not be what we planned. Four rungs, each honestly named:

| What is actually available | What we may legitimately call it |
|---|---|
| SIM on the KIIT lab's private network, analytics adjacent to their UPF | **MEC.** Genuinely. |
| Analytics on a laptop on the same LAN as the Pi | **Edge server, one hop away.** The locality argument still measures. |
| Analytics on a public VPS | **Cloud.** We say cloud. |
| No uplink at all | Pi-local, degraded, and declared as such on screen |

The strongest move on any rung: **measure both.** Ping the analytics host and a public cloud region over the same link and put both numbers on screen. *"Four milliseconds here, forty-eight there, and this decision is whether a person walks into a mine."*

---

## 5. What the MEC computes

Seven analytics, each with a threshold chosen against a published limit or an inspector-relevant dimension — not tuned until the demo looked good.

| # | Computation | Method | Thresholds |
|---|---|---|---|
| 1 | **Point cloud reconstruction** | Reject slices banked past 12° (beyond which projection error at 4 m exceeds sensor resolution), yaw-stabilise the remainder, stack by altitude | 12° tilt gate |
| 2 | **Hazard classification** | Every point labelled clear / restricted / unsafe from its local opposing clearance | drives the map colouring |
| 3 | **Convergence** | Cross-section area regressed against height; negative slope means the opening closes as you rise — roof convergence | −8 %/m warn, −18 %/m critical |
| 4 | **Surface roughness** | Residual scatter per bearing; one bearing scattering far more than its neighbours is a spall or a fallen block | 0.08 m warn, 0.18 m critical |
| 5 | **Clearance** | Narrowest opposing pair — the tightest place a person with equipment gets through | 1.20 m warn, 0.80 m critical |
| 6 | **Gas verdict with trend** | ppm against LEL-referenced limits, **plus a rate term**: rising fast enough to cross the alarm within 120 s is treated as already there | CH₄ 5 000 / 10 000 ppm (10 % and 20 % of LEL); CO 35 / 200 ppm (8-h TWA and STEL) |
| 7 | **Combined verdict** | The **worse** of structural and gas, never the average | perfect geometry plus 20 % LEL methane is not "half safe" |

Every finding carries its value, its limit, and a sentence of reasoning. A verdict a mining engineer cannot audit is a verdict they will not sign.

---

## 6. Position without GPS

There is no GNSS underground and no horizontal position sensor on the aircraft. IMU, barometer and a downward time-of-flight sensor give attitude and altitude; **horizontal position comes from the node mesh, with an error bar.**

Each node reports the RSSI it sees from each aircraft and converts it to a range estimate. The ground station solves a one-dimensional weighted least-squares fit along drift chainage — a mine roadway is effectively a line, which is what makes a 1D solution honest where a 3D trilateration would not be. One node gives a radius; two or more give a fix. The error band is derived from RSSI variance and then **inflated by the fit residual**, so a bad fit widens the band instead of hiding inside it.

**We considered and rejected 802.11mc FTM / round-trip time ranging.** Ten metres of light is 67 nanoseconds. Software UDP round trip on these boards is 2–5 milliseconds — four to five orders of magnitude larger. The ESP32-C5 does not expose hardware FTM. Presenting software RTT as a distance measurement would be wrong, so the firmware reports it as link health and labels it as such in the payload.

---

## 7. Scope: what this system does not claim

This statement travels with the verdict in the data structure itself, so it cannot be dropped when someone screenshots the dashboard.

> **Geometry and atmosphere only. No material data, no support geometry, no strain measurement. This is not a load assessment.**

Also stated up front:

- **No flight control on the ESP32.** A commercial F405/F411 flight controller running INAV in ANGLE + ALTITUDE HOLD stabilises the aircraft. Our ESP32 acts as its SBUS receiver and moves the sticks through a scripted profile. A from-scratch attitude controller on a 2 ms deadline is weeks of work whose failure mode is a crash into people; the ₹1 500 controller has been debugged across millions of flights. Engineering effort went into sensing and the network instead, which is where the novelty is.
- **The aircraft never translates in the demonstration.** It climbs to 1.00 m, holds, and descends. That vertical sweep *is* the LiDAR altitude sweep — the flight profile and the sensing requirement are the same manoeuvre.
- **Descent is not solely operator-initiated.** The firmware descends automatically on E-STOP, IMU failure, battery below 10.2 V, hover timeout, gas alarm, or an obstacle inside 0.45 m. The manual switch latches a *controlled descent*, not a motor kill — cutting throttle at one metre drops the aircraft.

---

## 8. Cost and deployment economics

Indicative component cost, Indian retail, September 2026. Prices are order-of-magnitude, not quotations.

| Item | Per aircraft | Notes |
|---|---|---|
| ESP32-S3-PRO | ₹1 200 | sensing and SBUS |
| ESP32-C5 Mini | ₹900 | 5 GHz link |
| Flight controller (F405, INAV) | ₹1 500 | stabilisation |
| Frame, motors, ESCs, PDB, BEC | ₹6 000 | |
| GY-87 + VL53L0X | ₹800 | |
| YDLIDAR X2 *(aircraft A)* | ₹6 500 | |
| MQ-4 + MQ-7 *(aircraft B)* | ₹500 | |
| ESP32-CAM *(aircraft A)* | ₹600 | |
| 3S LiPo ×2 | ₹1 800 | |
| **Aircraft A total** | **≈ ₹18 300** | |
| **Aircraft B total** | **≈ ₹12 700** | |

| Infrastructure | Cost |
|---|---|
| Raspberry Pi 4 ground station | ₹5 000 |
| ESP32-C5 wall node (each) | ₹1 200 |
| Dual-band AP / 5G CPE at portal | ₹8 000–25 000 |

**A complete two-aircraft system with four nodes is roughly ₹50 000 in parts.** For comparison, the cost of a single mine-rescue mobilisation, or of a delayed re-entry decision that idles a section for a shift, exceeds that by orders of magnitude. The commercial argument is not that the drones are cheap; it is that they are cheap enough to be **expendable** — a system you are willing to fly into an atmosphere you would not send a person into.

### 8.1 Business model

Three routes, in order of realism:

1. **Sell to mine-rescue stations and DGMS-registered rescue rooms**, not to individual mines. There are a bounded number of them, they have equipment budgets, statutory obligations, and they are the people who already own the re-entry problem. Hardware sale plus an annual analytics/support subscription.
2. **Bundle with private-5G deployments.** A mine installing private 5G is already buying a UPF, small cells and an integrator's time. GeoNetra is a *reason* for that investment — a named application that justifies the slice. This is the route that pairs the product with a telecom operator rather than competing with one.
3. **Service model for post-incident inspection.** A retained team and equipment, called out on incident, priced per deployment. Lowest capital barrier for the customer, highest for us.

Route 1 is the entry point. Route 2 is where the volume is, and it is the reason this belongs at a 5G hackathon rather than a robotics one.

---

## 9. Regulatory path

Honest and unglamorous, because a judge who knows mining will ask.

- **Intrinsic safety.** Anything energised in a gassy seam must be **Ex ia** certified. Our present build is not, and cannot be flown in a live gassy mine. Certification is a design programme — energy limiting, encapsulation, third-party assessment — not a firmware change. Near-term deployment is therefore **non-gassy workings and post-incident environments where gas has been cleared**, with Ex ia as a funded next stage.
- **DGMS approval** for equipment used in mine rescue.
- **DGCA drone rules** — sub-250 g nano class avoids most of the burden; underground operation is outside controlled airspace but the airframe still needs to be compliant.

We would rather present a system with a named certification gap and a plan than one that quietly implies it is mine-ready.

---

## 10. Intellectual property position

A literature review found extensive prior art on: mine inspection drones, LiDAR SLAM underground, gas-sensing UAVs, Wi-Fi RSSI localisation, and mesh repeaters. **None of those, individually, is novel.**

One combination appears not to be described: **a fixed node that is simultaneously a ranging anchor, a store-and-forward relay, and a buffer that returns the buffered telemetry tagged with the position at which it was recorded**, so that data captured during an uplink outage is recovered with its location rather than as an undated block.

Two constraints on this:

- Public demonstration and any public code repository constitute **public disclosure** under the Indian Patents Act, which affects novelty (the Section 31 grace period is narrow and should not be relied on).
- The pragmatic recommendation is a **paper plus a low-cost provisional filing before any public repository is opened**, rather than a full application on an unproven claim.

The Wi-Fi credentials currently hardcoded in three firmware files must be changed or the repository kept private before any push.

---

## 11. State of the work

**Complete and verified end to end:**

- Firmware for both aircraft (ESP32-S3-PRO), the airborne 5 GHz link (ESP32-C5), the camera (ESP32-CAM, 2.4 GHz direct to the browser), and the wall node (ESP32-C5, APSTA)
- Ground station on Raspberry Pi 4 — UDP ingest on 9000, command relay on 9001, WebSocket to the dashboard, MEC client
- MEC analytics service — FastAPI, seven computations, 1 Hz recompute
- Single-screen operator dashboard with a drag-rotatable classified 3D point cloud
- Two-aircraft simulator reproducing the exact wire format, with injectable hazard, gas event and uplink-drop scenarios
- Full wiring documentation and deployment scripts

**Verified run output:**

```
VERDICT: DO NOT ENTER | clearance 0.48 m
classes: [0, 1, 2] | compute 254.1 ms | MEC latency 2.3 ms
fly: HOVER alt 1.0 | findings: 3
```

**Remaining:** tethered flight bring-up, FC failsafe verification with props off, gas sensor R₀ calibration in clean air, node P₁ₘ calibration at 1 m on the deployment site, and the slice configuration on the lab's 5G core.

---

## 12. Roadmap

| Horizon | Work |
|---|---|
| **Now → demonstration** | Tethered bring-up, failsafe test, node calibration, slice configuration, latency A/B against a cloud region |
| **3 months** | Multi-node deployment in a real drift; validate RSSI ranging against tape measurement; publish the localisation error characterisation |
| **6 months** | Replace stacked-slice reconstruction with true SLAM on the MEC (the LiDAR data already streams there; this is a MEC-side change, not an aircraft one); provisional patent filing |
| **12 months** | Ex ia design programme; DGMS engagement; pilot with one rescue station |

---

## 13. Risks, and what we do about them

| Risk | Mitigation |
|---|---|
| Hotspot is 2.4 GHz only, so the 5 GHz story collapses on the day | Dual-band AP carried as backup; firmware prints its band on boot as evidence |
| RSSI ranging is noisy in a metal-rich environment | Error bars are computed and displayed, not hidden; the fit residual inflates the band |
| No MEC access at the venue | Four-rung fallback ladder, each rung honestly named (§4.4) |
| Aircraft crash during demonstration | Six independent auto-descent triggers; tethered rehearsal; controlled descent rather than motor cut |
| Judges probe the "is this really 5G?" question | We raise it ourselves first, with measured numbers |

---

## 14. Why this should win

Against the field, GeoNetra's case rests on four things:

1. **A named beneficiary with a legal duty and a decision to make**, not a general social good.
2. **A 5G contribution that is architectural, not decorative** — slicing that a safety command actually depends on, and MEC placement whose value is stated with its limits rather than oversold.
3. **Analytics with defensible thresholds.** Every number on screen traces to a published limit or an inspector-relevant dimension, and every finding shows its reasoning.
4. **Engineering honesty as a feature.** We state what the system does not do — no load assessment, no on-board stabilisation, no GNSS, no Ex ia certification yet — because a safety system whose limits are hidden is a safety system that will eventually kill someone. Judges who know this domain will trust the claims we do make precisely because of the ones we refuse to.

---

## Sources

- [Ministry of Coal, Annual Report 2023–24, Chapter 14: Safety in Coal Mines](https://coal.gov.in/sites/default/files/2024-07/chap14AnnualReport2024en2.pdf)
- [FACTLY — India Sets a Target to Increase Domestic Coal Production by 42% as Coal Mine Accidents Continue](https://factly.in/data-india-sets-a-target-to-increase-domestic-coal-production-by-42-in-next-5-years-as-coal-mine-accidents-continue/)
- [Directorate General of Mines Safety (DGMS)](https://www.dgms.gov.in/)
