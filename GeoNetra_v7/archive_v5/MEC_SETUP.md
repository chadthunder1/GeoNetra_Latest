# GeoNetra — bringing the MEC up, step by step

This is the stage you are deferring. Nothing here is needed for a working
demo; it is what turns *measurement* into *a decision*, and it is where the
5G part of the project actually lives.

Work through it in order. Each stage is independently useful, and you can
stop at any of them and still have something honest to present.

---

## 0. What "the MEC" actually is here

A small HTTP service — `mec/mec_server.py`, 408 lines — that:

1. receives raw scans and gas readings from the ground station (`POST /ingest`)
2. recomputes an analysis once a second
3. serves the result (`GET /analysis`)

The ground station pushes at 5 Hz, polls at 1 Hz, and **the dashboard
renders only what comes back**. The moment the MEC is running, the local
raw-mode reconstruction switches itself off, so the two can never disagree
on screen.

What makes it a *MEC* rather than just a server is **where it sits**: inside
the operator's network, reached by local breakout at the UPF, so traffic
never touches the public internet. That is stage 3 below. Stages 1 and 2
are the same software somewhere less exotic — and you should say so plainly
rather than calling a laptop a MEC.

---

## Stage 1 — run it on your laptop (30 minutes)

The point of this stage is to see the analytics work at all.

### 1.1 Install

On your laptop, in the project folder:

```bash
pip install fastapi uvicorn numpy
python3 mec/mec_server.py --port 8100
```

It should print that it is listening. Check it:

```bash
curl http://localhost:8100/health
```

### 1.2 Point the ground station at it

The ground station finds the MEC through one environment variable. On the
Pi, find your laptop's address on the shared network first (`ipconfig` on
Windows, `ip addr` on Linux), then:

```bash
GEONETRA_MEC=http://<laptop-ip>:8100 python3 gs_server.py
```

The startup line changes from `[mec] NOT CONFIGURED` to `[mec] http://...`.

### 1.3 Verify with the simulator, before any hardware

```bash
python3 mec/mec_server.py --port 8100                     # terminal 1
GEONETRA_MEC=http://127.0.0.1:8100 python3 gs_server.py   # terminal 2
python3 sim_two.py --hazard --nodes 2                     # terminal 3
```

Open the dashboard. What should change:

| Before | After |
|---|---|
| **RAW TELEMETRY** banner | **DO NOT ENTER** / **CAUTION** / **CLEAR** |
| map "built on the ground station" | "reconstructed at the MEC" |
| points coloured by height | points coloured **green / amber / red** |
| "raw sensor reading" | a gas verdict with a trend term |
| footer: packet counts | footer: ranked findings with values and limits |
| chip **MEC OFF** | chip **MEC ⟨n⟩ ms** |

`--hazard` narrows the section above 0.55 m so the analytics have a real
clearance violation to find. You should get `DO NOT ENTER`, a red pinch in
the cloud, and three findings.

**If you see that, the analytics work.** Everything after this is about
where the box lives, not whether the code is right.

---

## Stage 2 — make it survive the demo (1 hour)

### 2.1 Run it as a service, not a terminal

On whatever machine hosts it, so it comes back after a reboot:

```bash
sudo tee /etc/systemd/system/geonetra-mec.service >/dev/null <<'EOF'
[Unit]
Description=GeoNetra MEC analytics
After=network-online.target

[Service]
ExecStart=/usr/bin/python3 /home/geonetra/geonetra/mec/mec_server.py --port 8100
Restart=always
RestartSec=3
User=geonetra

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable --now geonetra-mec
```

### 2.2 Put the variable in the ground station's unit

Editing the command line every time is how you end up demoing in raw mode
by accident. In `/etc/systemd/system/geonetra.service`:

```
[Service]
Environment=GEONETRA_MEC=http://<mec-ip>:8100
```

then `sudo systemctl daemon-reload && sudo systemctl restart geonetra`.

### 2.3 Watch the latency number

The header chip shows the measured round trip. On the same LAN expect
single-digit milliseconds. If it climbs above ~50 ms, the traffic is going
somewhere it should not.

---

## Stage 3 — make it a real MEC (the part that needs other people)

This is where you stop being able to do it alone, so start the conversation
early — the lead time is not yours to control.

### 3.1 What you are asking for

Email the KIIT 5G Lab and ask for three things:

1. **A SIM or CPE on their private 5G network**, for the Raspberry Pi's
   uplink.
2. **A host inside that network** — a VM or a small box adjacent to their
   UPF — where you can run `mec_server.py` on port 8100.
3. **Local breakout** configured so traffic from your SIM to that host
   stays inside the operator network and never egresses to the internet.

Point 3 is the one that matters and the one people forget to ask for.
Without it you have a cloud server that happens to be nearby.

### 3.2 Network slicing, if they will let you

If the lab's core supports it, ask for the three slices in the paper:

| Traffic | Slice | SST | 5QI |
|---|---|---|---|
| Commands, safety telemetry | URLLC | 2 | 82/83 |
| Video | eMBB | 1 | 6/8 |
| Node health, buffered flush | mMTC | 3 | 9 |

If they will not, that is fine — say so, and demonstrate the argument
instead (§4 below).

### 3.3 Say the right word

Be precise about what you have, because a telecom panel will know:

| What you actually have | What you may call it |
|---|---|
| SIM on the lab's private network, analytics beside their UPF | **MEC.** Genuinely. |
| Analytics on a laptop on the same LAN as the Pi | **Edge server, one hop away.** |
| Analytics on a public VPS | **Cloud.** Say cloud. |

---

## Stage 4 — the measurements that make it an argument

Running the MEC is not a result. These two experiments are.

### 4.1 Locality: edge vs cloud, same link

From the Pi, over the same bearer:

```bash
ping -c 20 <mec-ip>              # your edge host
ping -c 20 <a public cloud host> # e.g. a Mumbai region endpoint
```

Put both numbers on a slide. *"Four milliseconds here, forty-eight there,
and this decision is whether a person walks into a mine."* That is a real,
defensible 5G result and it works on any of the three rungs above.

### 4.2 Slicing: does it actually protect the command path?

Measure end-to-end command latency — operator click to airborne
acknowledgement — under two conditions:

1. video on a separate eMBB slice
2. everything on one undifferentiated bearer, with the video stream running

The prediction is bounded latency in the first case and unbounded,
video-bitrate-dependent latency in the second. If you get that, you have
shown slicing is a safety mechanism rather than a configuration detail —
and that is the strongest single result available to this project.

---

## 5. What the MEC computes, so you can defend it

Seven analytics. Every threshold traces to a published limit or a dimension
an inspector cares about — none of them were tuned until the demo looked
good.

| # | Computation | Thresholds |
|---|---|---|
| 1 | Point cloud: reject slices banked past 12°, yaw-stabilise, stack by altitude | 12° tilt gate |
| 2 | Hazard class per point from local opposing clearance | drives the colours |
| 3 | Convergence: cross-section area regressed against height | −8 %/m warn, −18 %/m critical |
| 4 | Surface roughness: residual scatter per bearing | 0.08 m warn, 0.18 m critical |
| 5 | Clearance: narrowest opposing pair | 1.20 m warn, 0.80 m critical |
| 6 | Gas verdict **with a rate term** — crossing the alarm within 120 s counts as alarmed | CH₄ 5 000 / 10 000 ppm; CO 35 / 200 ppm |
| 7 | Combined verdict: the **worse** of structural and gas, never the average | — |

### The honest caveat, which you should volunteer

At this scale the analytics are a few hundred milliseconds of NumPy over a
few kilobytes. A Raspberry Pi could run them. What edge placement buys is
not horsepower — it is the topology that scales (many aircraft, many sites,
one analytics service, one place to change a threshold when a regulator
changes a limit) and the guarantee that safety traffic never leaves the
operator's network.

Say that yourself before someone asks. It costs you nothing and it is the
difference between a student project and an engineering argument.

---

## 6. Order of work, if you have limited time

| Priority | Task | Why |
|---|---|---|
| 1 | Stage 1 on your laptop | proves the analytics; half a day |
| 2 | §4.1 latency measurement | a real result, works on any rung |
| 3 | Stage 2 systemd | stops you demoing in raw mode by accident |
| 4 | Email the 5G Lab | long lead time, start it now |
| 5 | §4.2 slice measurement | strongest result, needs the lab |
| 6 | Stage 3 proper MEC | depends entirely on others |

Items 1 and 2 are yours and take a day. Item 4 costs one email and should
be sent before you do anything else.
