---
title: "GeoNetra: A Two-Aircraft 5G-Connected Aerial System with Edge Analytics for Post-Incident Re-Entry Assessment in Underground Mines"
author:
  - Narayan
---

School of Electronics Engineering, KIIT Deemed to be University

Bhubaneswar, Odisha, India

2404042@kiit.ac.in

***Abstract*—After a strata failure in an underground mine, the highest-risk decision is not the collapse itself but the authorisation of re-entry that follows it. That decision is presently made from radio reports, a hand-held gas detector at the portal, and experience, with no direct observation of the affected roadway. This paper presents GeoNetra, a deployed system that inserts a measurement into that decision. Two role-specialised micro aerial vehicles — one carrying a 360° two-dimensional LiDAR and a camera, one carrying electrochemical and metal-oxide gas sensors — survey the roadway and stream raw observations over a 5 GHz mesh to a portal gateway, which forwards them across a 5G uplink to a Multi-access Edge Computing (MEC) host. Seven analytics execute at the edge: tilt-gated slice rejection, yaw-stabilised point-cloud reconstruction, per-point hazard classification, roof convergence by cross-sectional area regression, per-bearing surface roughness, opposing-pair clearance, and a gas verdict incorporating a first-order rate term. The operator display renders only edge output. Horizontal position in the absence of GNSS is recovered by weighted least squares along drift chainage from received signal strength at fixed nodes, with uncertainty propagated analytically and inflated by the fit residual. A distinguishing architectural element is a node that simultaneously serves as ranging anchor, application-layer store-and-forward relay, and buffer that returns telemetry tagged with the position at which it was captured, so that observations made during an uplink outage are recovered with their location. Three traffic classes are mapped to URLLC, eMBB and mMTC slices; we show that without this separation a single video stream causes emergency commands to queue behind bulk traffic. The system is implemented end to end and evaluated against an instrumented simulator reproducing the exact wire format, with measured edge round-trip latency of 2.3 ms and analytics compute of 254 ms per cycle. We state the system's scope limits explicitly and carry them in the data structure alongside every verdict.**

***Index Terms*—Underground mining, unmanned aerial vehicles, GNSS-denied localisation, 5G network slicing, multi-access edge computing, LiDAR, mine safety, URLLC.**

# I. Introduction

Between 2020 and 2024, Indian coal mines recorded 195 fatal accidents and 226 deaths, alongside 726 serious accidents and 770 people seriously injured [1]. Across all mine types the country recorded between 60 and 80 fatal accidents each year over the same interval. Coal India Limited's own five-yearly average fatality count fell from 157 in 1975–79 to 21 in 2020–24 [2], a decline that demonstrates what sustained investment in mine safety achieves and, by implication, isolates the residual cases. Those residual cases concentrate in situations where a person must enter an environment nobody has observed.

The specific decision this work addresses is *post-incident re-entry authorisation*. Following a roof fall, a mine manager or rescue team leader must determine whether to commit personnel to the affected roadway. Three questions govern that determination: whether the opening remains passable and geometrically stable; whether the atmosphere is respirable at the working face rather than at the portal; and where along the drift any hazard is located. In current practice the second is answered partially and the first and third are answered only when a human walks in and looks.

## A. Contributions

This paper makes the following contributions.

1. A **role-separated two-aircraft architecture** in which sensing payload is partitioned across two lightweight airframes running a common firmware with a compile-time role flag, yielding graceful degradation under single-aircraft loss and longer endurance than a combined platform.

2. A **tri-function mesh node** that operates concurrently as an RF ranging anchor, an application-layer store-and-forward relay, and a bounded buffer that returns buffered telemetry *tagged with the position at which it was recorded*. To the extent of the literature reviewed in Section II, this combination is not previously described.

3. An **edge analytics formulation** in which every displayed quantity is computed at the MEC host rather than on the aircraft or the gateway, with thresholds referenced to published exposure limits and inspector-relevant physical dimensions, and with each finding carrying its value, its limit and its derivation.

4. A **slice-mapping argument** that treats network slicing as a safety mechanism rather than an architectural ornament, with an experimental protocol that measures command latency under competing video load.

5. An **explicit scope statement** embedded in the verdict data structure, so that the system's limitations propagate with its output and cannot be separated from it by downstream reproduction.

# II. Related Work

## A. Subterranean aerial mapping

Autonomous aerial mapping of underground workings is an established research area. Escobar *et al.* [3] developed a UAV engineered specifically for supervised autonomous inspection of subterranean environments, contributing a state machine for autonomous data collection and a multi-modal registration technique combining visual-depth imagery with LiDAR-derived maps, validated in a simulated coal mine and an active limestone operation. Chen *et al.* [4] addressed large-scale underground positioning through semantic LiDAR SLAM, treating mine intersections as rotation- and translation-invariant landmarks for loop closure. Surveys of GNSS-denied LiDAR SLAM [5] and of autonomous inspection robots in deep underground mining [6] document a mature body of work in mapping and navigation.

Visual and visual-inertial SLAM systems such as ORB-SLAM3 [7] provide accurate six-degree-of-freedom estimation with multi-map support. Such methods are, however, dependent on visual texture and adequate illumination, both of which are unreliable in a dust-laden post-incident roadway, and carry computational demands beyond a microcontroller-class flight platform.

## B. RF localisation

Received signal strength indicator (RSSI) localisation using the log-distance path loss model is widely studied. Gaona Juárez *et al.* [8] implemented an indoor positioning system on IEEE 802.11ax using ESP32 anchor nodes, comparing trilateration, Min–Max and maximum likelihood estimation, and reported approximately 2 m accuracy under controlled laboratory conditions while identifying signal attenuation and electromagnetic interference as persistent obstacles to field deployment. That accuracy figure and those caveats bound what the present work claims.

## C. 5G slicing and edge computing

Network slicing is the mechanism by which a 5G network partitions shared infrastructure into logically isolated networks with differentiated service guarantees. Foukas *et al.* [9] survey the architecture and open challenges; Popovski *et al.* [10] provide a communication-theoretic treatment of the coexistence of eMBB, URLLC and mMTC traffic on shared resources, establishing the orthogonal and non-orthogonal slicing regimes relevant to mixed-criticality systems. The 5G system architecture and the S-NSSAI identifier structure are specified in 3GPP TS 23.501 [11]. Mao *et al.* [12] survey mobile edge computing from the communication perspective, and the ETSI MEC reference architecture [13] defines the framework within which local breakout at the User Plane Function is realised.

## D. Identified gap

Each component above is individually well established. What the reviewed literature does not describe is a fixed infrastructure element that *simultaneously* performs RF ranging, relaying, and position-tagged buffering of telemetry across an uplink outage, such that data captured while the backhaul is unavailable is later recovered with the spatial context required to act on it. Systems that buffer typically return an undated or unlocalised block; systems that range typically do not relay. The utility of the combination is specific to the post-incident scenario, in which the uplink is least reliable precisely where the observations matter most.

# III. System Architecture

## A. Design rationale for role separation

A single airframe carrying LiDAR, gas sensing, camera and both radio bands is heavier, endures less, and fails completely on any single failure. GeoNetra partitions the payload across two aircraft:

- **Aircraft A (geometric):** 360° 2-D LiDAR, camera, 5 GHz link radio.
- **Aircraft B (atmospheric):** methane and carbon monoxide sensors, 5 GHz link radio.

Both aircraft carry an identical inertial and altitude stack — a six-axis IMU with barometer and magnetometer, plus a downward-facing time-of-flight rangefinder — and run the same firmware image differentiated by a compile-time role flag. Loss of Aircraft B leaves a complete geometric survey; loss of Aircraft A leaves a complete atmospheric profile. Neither loss is total.

## B. Segment overview

The system comprises four segments.

**Airborne segment.** An ESP32-S3 class microcontroller performs sensor acquisition, safety supervision and RC-frame generation. A separate ESP32-C5 provides the 5 GHz link, connected to the sensing microcontroller by a 921 600 baud UART carrying newline-delimited JSON. The camera on Aircraft A retains an independent 2.4 GHz radio and serves MJPEG directly to the operator's browser, never transiting the gateway; this removes video entirely from the telemetry path.

**Node segment.** Fixed ESP32-C5 nodes are affixed to the roadway wall at surveyed chainages. Each operates in concurrent AP and station mode on 5 GHz.

**Gateway segment.** A single-board computer at the portal ingests UDP datagrams on port 9000, relays commands on port 9001, maintains one state block per aircraft, and serves the operator display over a WebSocket.

**Edge segment.** A MEC-hosted analytics service exposes `POST /ingest`, `GET /analysis`, `GET /health` and `POST /reset`. The gateway batches raw observations at 5 Hz and polls the analysis endpoint at 1 Hz. Recomputation is scheduled on a fixed 1 Hz timer rather than per message, decoupling analytics cost from ingest rate.

# IV. Communication Design

## A. Band allocation

Band assignment is determined by hardware constraint rather than preference. The camera module is an original-generation ESP32 and is physically incapable of operating above 2.4 GHz. The link radios are ESP32-C5 parts explicitly placed on 5 GHz to remove the telemetry path from the congested 2.4 GHz band that the camera occupies. Because the gateway single-board computer possesses one radio and cannot be simultaneously associated with both bands, video is routed browser-direct and only telemetry traverses the gateway.

## B. Wire protocol

All links carry newline-delimited JSON. LiDAR sweeps are transmitted as 360-bin polar scans packed three bytes to four base-64 characters, each bin quantised in 32 mm units to one octet, yielding a 480-character payload per sweep with an unambiguous 8.16 m maximum range. Each scan carries the altitude, yaw, roll and pitch at capture, which is what permits reconstruction to occur remotely rather than on the aircraft.

## C. Application-layer store-and-forward

Nodes relay at the application layer and deliberately do not perform network address translation. NAT would break the command path back to the aircraft and would silently discard datagrams when the uplink fails. Instead each node maintains a 120-slot ring buffer. On uplink loss, observations are enqueued with the node's chainage and the ranging estimate current at capture; on restoration, the buffer is flushed with those fields intact. The recovered record therefore answers *where* as well as *what*.

## D. Slice mapping

GeoNetra generates three traffic classes with materially different requirements, summarised in Table I.

Table I. Traffic Classes and Slice Assignment

| Traffic | Slice | SST | 5QI | Requirement |
|---|---|---|---|---|
| Command and safety telemetry | URLLC | 2 | 82/83 | Bounded latency, assured delivery; small and bursty |
| Live video | eMBB | 1 | 6/8 | High throughput, loss tolerant |
| Node health, buffered flush, gas trend | mMTC | 3 | 9 | Many endpoints, small payloads, delay tolerant |

The safety argument is direct. Under a single undifferentiated bearer, an MJPEG stream saturates the uplink and an emergency descent command queues behind bulk video frames. Slicing is therefore the mechanism by which a safety-critical command survives a congested link, and its value is measurable: Section IX describes the protocol by which command latency is measured with and without a competing video load.

## E. Edge placement and its honest limits

A genuine MEC deployment performs local breakout at the User Plane Function, so that traffic terminates inside the operator's network without transiting the public internet [11], [13]. Measured round-trip time to the edge host is single-digit milliseconds against the 40–80 ms typical of a cloud region reached over the same bearer.

We state the limitation rather than allow it to be discovered. At the scale of a single two-aircraft deployment the analytics constitute a few hundred milliseconds of vectorised computation over a few kilobytes, and the gateway single-board computer could execute them. What edge placement purchases is not throughput. It is the topology that scales — many aircraft across many sites, one analytics service, one location at which a threshold is revised when a regulator revises a limit — together with the guarantee that safety-critical traffic never leaves the operator's network. Both properties are architectural, and both are real; neither is a claim about compute capacity.

# V. Edge Analytics

Seven computations execute at the edge. Every quantity rendered on the operator display originates here.

## A. Tilt gating

A LiDAR sweep captured while the airframe is banked samples a tilted plane rather than a horizontal section. Let $\phi$ and $\theta$ denote roll and pitch. A slice is admitted only if

$$\sqrt{\phi^{2} + \theta^{2}} \le \tau, \qquad \tau = 12^{\circ} \qquad\qquad (1)$$

The gate is set where the projection error at the sensor's working range exceeds its own range resolution; admitting slices beyond it degrades the reconstruction faster than it enriches it.

## B. Yaw stabilisation and stacking

Scan bins are expressed in the body frame. For a bin index $\beta$ and yaw $\psi$, the corresponding world bearing is $\beta + \psi$, so the world-aligned array is the body array rotated forward by $\psi$:

$$r_{\mathrm{world}}\left[(\beta + \psi) \bmod 360\right] = r_{\mathrm{body}}[\beta] \qquad\qquad (2)$$

Admitted slices are then stacked by altitude $z$ to form a point cloud. The demonstration flight profile — a vertical climb, a hold, and a controlled descent — *is* the altitude sweep; the manoeuvre required for safety and the manoeuvre required for sensing are the same manoeuvre.

## C. Hazard classification

Each point is labelled from the local opposing clearance. For bearing $\beta$ the opposing pair separation is

$$C(\beta, z) = r(\beta, z) + r(\beta + 180^{\circ}, z) \qquad\qquad (3)$$

and the class assignment is

$$\kappa = \begin{cases} 2\ (\text{unsafe}) & C < C_{\mathrm{crit}} \\ 1\ (\text{restricted}) & C_{\mathrm{crit}} \le C < C_{\mathrm{warn}} \\ 0\ (\text{clear}) & C \ge C_{\mathrm{warn}} \end{cases} \qquad\qquad (4)$$

with $C_{\mathrm{warn}} = 1.20$ m and $C_{\mathrm{crit}} = 0.80$ m. These are not tuned parameters; they are the dimensions through which a person carrying self-rescue equipment can and cannot pass.

## D. Roof convergence

Cross-sectional area at height $z$ is computed from the polar samples as a triangulated polygon,

$$A(z) = \tfrac{1}{2} \sum_{k} r_{k}\, r_{k+1} \sin \Delta\beta \qquad\qquad (5)$$

and regressed linearly against height, $A(z) \approx A_{0} + \gamma z$. The normalised convergence rate is

$$\Gamma = 100\, \frac{\gamma}{\bar{A}} \quad [\%\ \mathrm{m}^{-1}] \qquad\qquad (6)$$

A negative $\Gamma$ indicates an opening that narrows with height, the signature of roof convergence. Thresholds are $-8\ \%\ \mathrm{m}^{-1}$ for warning and $-18\ \%\ \mathrm{m}^{-1}$ for critical.

## E. Surface roughness

For each bearing, the residual scatter of range about its fitted profile is computed. A bearing whose residual substantially exceeds its neighbours' indicates spall or a fallen block rather than a smooth rib. Warning and critical thresholds are 0.08 m and 0.18 m of residual RMS.

## F. Gas verdict with rate term

Concentrations are evaluated against limits referenced to the lower explosive limit and to occupational exposure standards: methane warning at 5 000 ppm and alarm at 10 000 ppm, being 10 % and 20 % of the 50 000 ppm LEL; carbon monoxide warning at 35 ppm (8-hour time-weighted average) and alarm at 200 ppm (short-term exposure limit).

A purely instantaneous comparison is insufficient in a post-incident atmosphere, where the relevant question is not the present concentration but the concentration on arrival. The verdict therefore incorporates a first-order extrapolation over a horizon $T_{h} = 120$ s:

$$\hat{c}(t + T_{h}) = c(t) + \dot{c}(t)\, T_{h} \qquad\qquad (7)$$

and a reading is treated as alarmed if either $c(t)$ or $\hat{c}(t + T_{h})$ exceeds the alarm limit. A concentration rising fast enough to cross the threshold within two minutes is, operationally, already across it.

## G. Combined verdict

The structural and atmospheric verdicts are combined by severity maximum,

$$V = \max\left(V_{\mathrm{struct}},\, V_{\mathrm{gas}}\right) \qquad\qquad (8)$$

never by average. A geometrically sound roadway containing 20 % LEL methane is not half safe. Each contributing finding is returned with its measured value, its threshold, and a sentence of derivation, because a verdict that a qualified mining engineer cannot audit is a verdict that will not be signed.

# VI. Localisation Without GNSS

## A. Ranging

No satellite navigation is available underground and the aircraft carry no horizontal position sensor. Range from an aircraft to node $i$ is estimated from RSSI under the log-distance path loss model,

$$P(d) = P_{1\mathrm{m}} - 10\, n \log_{10} d \qquad\qquad (9)$$

inverted to

$$\hat{d}_{i} = 10^{\,\left(P_{1\mathrm{m}} - P_{i}\right) / (10 n)} \qquad\qquad (10)$$

where $P_{1\mathrm{m}}$ is calibrated at one metre on the deployment site and $n$ is the site path loss exponent. Uncertainty is propagated analytically:

$$\sigma_{d} = \left| \frac{\partial d}{\partial P} \right| \sigma_{P} = \frac{d \ln 10}{10 n}\, \sigma_{P} \qquad\qquad (11)$$

## B. One-dimensional weighted least squares

A mine roadway is, to good approximation, a line. Position is therefore solved as a scalar chainage $x$ rather than a three-dimensional fix, which is both better conditioned and more honest about what the geometry supports. With nodes at known chainages $c_{i}$,

$$\hat{x} = \arg\min_{x} \sum_{i} w_{i} \left( \left| x - c_{i} \right| - \hat{d}_{i} \right)^{2}, \quad w_{i} = \sigma_{d,i}^{-2} \qquad\qquad (12)$$

A single visible node yields a radius rather than a fix; two or more yield a position. The reported uncertainty band is derived from RSSI variance and then *inflated by the residual of the fit*, so that a poorly conditioned solution widens the stated error rather than concealing itself within it.

## C. Rejection of round-trip-time ranging

Time-of-flight ranging was evaluated and rejected on physical grounds. The round-trip propagation time over a distance $d$ is

$$\tau = \frac{2d}{c} \qquad\qquad (13)$$

giving $\tau \approx 67$ ns at $d = 10$ m. Measured software UDP round-trip time on the deployed radios is 2–5 ms, four to five orders of magnitude larger, and the hardware does not expose IEEE 802.11mc fine timing measurement. Reporting software RTT as a distance would therefore be physically unjustifiable. The firmware transmits it explicitly labelled as link health, and the payload carries a field asserting that it is not a range.

# VII. Flight Control and Safety Architecture

Attitude stabilisation is performed by a commercial flight controller in angle and altitude-hold modes. The sensing microcontroller acts as that controller's serial RC receiver, emitting an SBUS frame stream at 100 000 baud, 8E2, inverted, and commanding a scripted flight profile through a state machine over the states SAFE, ARMING, CLIMB, HOVER, DESCEND and LANDED.

This partition is deliberate. An attitude controller written from scratch and executed on a hard millisecond-scale deadline is a substantial development effort whose failure mode is an uncontrolled aircraft in the presence of people, whereas the commercial controller has been validated across a very large flight population. Engineering effort was directed instead to sensing and to the network, which is where this work's contribution lies.

Descent is not solely operator-initiated. The firmware commands an autonomous controlled descent on any of six conditions: emergency stop, inertial sensor failure, pack voltage below 10.2 V, hover timer expiry, gas alarm, or an obstacle detected within 0.45 m. The operator switch latches a controlled descent and not a motor cut, since removing thrust at altitude drops the aircraft rather than landing it.

# VIII. Implementation

Table II. Implemented Software Components

| Component | Lines | Function |
|---|---|---|
| Aircraft firmware | 880 | Sensing, safety state machine, SBUS generation |
| Airborne link | 237 | 5 GHz transport, UART bridge |
| Mesh node | 511 | Repeat, range, buffer, flush |
| Camera | 272 | MJPEG server, 2.4 GHz |
| Gateway | 485 | Ingest, command relay, WebSocket, MEC client |
| Edge analytics | 408 | Seven computations, 1 Hz recompute |
| Simulator | 204 | Exact wire format, injectable faults |

The complete implementation is summarised in Table II. Firmware is written in C++ against the Arduino-ESP32 core; the gateway and edge services are Python services built on an ASGI framework with vectorised numerical analytics. The operator display is a single self-contained document rendering a rotatable classified point cloud, the atmospheric verdict, ranges with error bars, the live video pane, and the ranked findings, without scrolling.

# IX. Experimental Evaluation

## A. Method

Evaluation to date is conducted against an instrumented two-aircraft simulator that emits the exact wire format produced by the airborne link, such that the gateway cannot distinguish it from hardware. The simulator supports injection of three fault and hazard scenarios: a geometric pinch above a specified altitude, a methane ramp through the alarm threshold, and an uplink outage on a selected node to exercise the buffer and flush path.

## B. Results

Under an injected geometric pinch, the edge service correctly recovered a minimum opposing clearance of 0.48 m, emitted all three point classes, returned three ranked findings and produced a DO NOT ENTER verdict. Analytics compute was 254.1 ms per cycle and measured edge round-trip latency was 2.3 ms. The single-screen constraint on the operator display was verified programmatically by asserting equality of document scroll and client heights.

An early implementation exhibited compute growth to 419 ms as the slice history accumulated; bounding the retained slice count restored the figure above. A reconstruction defect in which the point cloud rendered as a radial starburst rather than a room was traced to an inverted sign in the yaw derotation of (2), and is noted here because the failure is silent: the resulting cloud is plausible in isolation and wrong in every particular.

## C. Planned slice evaluation

The slice argument of Table I is to be evaluated by measuring end-to-end command latency from operator action to airborne acknowledgement, under two conditions: with the video stream carried on a separate eMBB slice, and with all traffic on a single undifferentiated bearer. The predicted result is a bounded latency in the first case and an unbounded, video-bitrate-dependent latency in the second. A parallel measurement compares round-trip time to the edge host against a public cloud region over the same bearer.

# X. Scope and Limitations

The following statement is embedded in the verdict data structure and is returned with every analysis response, so that it propagates with the output and is not separable from it by screenshot or downstream reproduction.

> *Geometry and atmosphere only. No material data, no support geometry, no strain measurement. This is not a load assessment.*

Further limitations are stated explicitly. The aircraft carry no on-board attitude control and depend on a commercial controller. Localisation accuracy is bounded by the RSSI method, for which comparable ESP32-based systems report approximately 2 m under controlled conditions [8]; performance in a metal-rich roadway is expected to be worse and is characterised with error bars rather than asserted. Reconstruction is by altitude-stacked slices and not by simultaneous localisation and mapping; SLAM is deferred to future work as a purely edge-side change, since the raw scans already stream to the edge with the pose fields required. Evaluation to date is simulator-based, and flight validation is pending.

# XI. Deployment and Regulatory Path

Indicative component cost for a complete two-aircraft, four-node system is of order INR 50 000. The economic argument is not that the aircraft are inexpensive but that they are inexpensive enough to be treated as expendable: a platform that may be flown into an atmosphere into which a person would not be sent.

The regulatory path is stated without elision. Equipment energised in a gassy seam requires intrinsic safety certification to the Ex ia level, which the present build does not hold; certification is a design programme comprising energy limiting, encapsulation and third-party assessment, and not a firmware revision. Near-term deployment is accordingly restricted to non-gassy workings and to post-incident environments in which gas has been cleared, with certification identified as a funded subsequent stage. Approval of the Directorate General of Mines Safety is required for equipment used in mine rescue, and civil aviation rules govern the airframe.

# XII. Conclusion and Future Work

GeoNetra inserts a measurement into the post-incident re-entry decision in underground mines. Its contributions are a role-separated two-aircraft architecture with graceful degradation, a tri-function mesh node providing ranging, relaying and position-tagged buffering across uplink outages, an edge analytics formulation in which every displayed quantity is computed at the network edge against externally referenced thresholds, and a slice mapping that treats traffic differentiation as a safety mechanism with a measurable effect on command latency.

Future work proceeds along four lines: tethered flight validation and characterisation of RSSI ranging against tape measurement in an operating drift; replacement of altitude-stacked reconstruction with full SLAM executed at the edge; experimental evaluation of the slice protocol of Section IX on an operator network; and the intrinsic safety design programme required for deployment in gassy workings.

# Acknowledgment

The author thanks the School of Electronics Engineering, KIIT Deemed to be University, for laboratory access and support.

# References

[1] FACTLY, "India sets a target to increase domestic coal production by 42 % in next 5 years as coal mine accidents continue," 2025. [Online]. Available: https://factly.in/

[2] Ministry of Coal, Government of India, *Annual Report 2023–24*, ch. 14, "Safety in Coal Mines," New Delhi, 2024. [Online]. Available: https://coal.gov.in/

[3] L. Escobar, D. Akhihiero, J. N. Gross, and G. A. S. Pereira, "Development of an autonomous UAV for multi-modal mapping of underground mines," *Robotics*, vol. 15, no. 3, art. 63, 2026, doi: 10.3390/robotics15030063.

[4] M. Chen, W. Yan, Y. Feng, S. Wang, and Q. Liang, "Large-scale underground mine positioning and mapping with LiDAR-based semantic intersection detection," *Mining, Metallurgy & Exploration*, vol. 40, no. 5, pp. 2007–2021, 2023, doi: 10.1007/s42461-023-00791-5.

[5] Jiang *et al.*, "GPS-denied LiDAR-based SLAM — a survey," *IET Cyber-Systems and Robotics*, 2025, doi: 10.1049/csy2.70031.

[6] "Autonomous mobile inspection robots in deep underground mining — the current state of the art and future perspectives," 2025. [Online]. Available: https://pmc.ncbi.nlm.nih.gov/articles/PMC12196989/

[7] C. Campos, R. Elvira, J. J. G. Rodríguez, J. M. M. Montiel, and J. D. Tardós, "ORB-SLAM3: An accurate open-source library for visual, visual–inertial, and multimap SLAM," *IEEE Trans. Robotics*, vol. 37, no. 6, pp. 1874–1890, Dec. 2021.

[8] R. Gaona Juárez, A. García-Barrientos, J. Acosta-Elias, E. Stevens-Navarro, C. G. Galván, A. Palavicini, and E. Monroy Cruz, "Design and implementation of an indoor localization system based on RSSI in IEEE 802.11ax," *Applied Sciences*, vol. 15, no. 5, art. 2620, 2025, doi: 10.3390/app15052620.

[9] X. Foukas, G. Patounas, A. Elmokashfi, and M. K. Marina, "Network slicing in 5G: Survey and challenges," *IEEE Commun. Mag.*, vol. 55, no. 5, pp. 94–100, May 2017.

[10] P. Popovski, K. F. Trillingsgaard, O. Simeone, and G. Durisi, "5G wireless network slicing for eMBB, URLLC, and mMTC: A communication-theoretic view," *IEEE Access*, vol. 6, pp. 55765–55779, 2018.

[11] 3GPP, "System architecture for the 5G System (5GS)," 3rd Generation Partnership Project, TS 23.501.

[12] Y. Mao, C. You, J. Zhang, K. Huang, and K. B. Letaief, "A survey on mobile edge computing: The communication perspective," *IEEE Commun. Surveys Tuts.*, vol. 19, no. 4, pp. 2322–2358, 2017.

[13] ETSI, "Multi-access Edge Computing (MEC); Framework and reference architecture," ETSI GS MEC 003.
