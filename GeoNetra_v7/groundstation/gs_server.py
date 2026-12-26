#!/usr/bin/env python3
"""
GeoNetra - two-aircraft ground station for Raspberry Pi 4
----------------------------------------------------------
Ingests UDP telemetry from both link boards (5 GHz) and from the
ESP32-CAM (2.4 GHz) on 9000, keeps one state block per aircraft, pushes
to the dashboard over a websocket, and relays commands back on 9001.

The video is NOT proxied through this process. The dashboard points an
<img> straight at the camera's own MJPEG server, so the frames go from
the camera to whatever browser is watching and never touch the Pi's CPU.
On a Pi 4 that distinction is the difference between a smooth stream and
a ground station that stops answering.

Flight setpoints use formation.py via the signed direct link.
    pip install fastapi uvicorn websockets --break-system-packages
    python3 gs_server.py
    -> http://<pi-address>:8000/
"""

import asyncio, json, math, os, socket, time, argparse, collections, pathlib
import urllib.request, urllib.error
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import HTMLResponse, JSONResponse
import uvicorn
import formation, recovery, quality
Q=quality.Quality({} if formation.SIM else None)

HERE = pathlib.Path(__file__).parent
DRONES = ("gas", "lidar")

# ------------------------------------------------------- localisation ----
#
# A drift is essentially one-dimensional: you are some number of metres in
# from the portal. That is the coordinate rescue teams already use, it is
# what "chainage" means, and solving in 1D instead of 3D is what makes the
# problem tractable from RSSI alone.
#
# Each node contributes |x - chainage_i| = d_i. One node gives you two
# candidate positions (a radius, not a fix). Two or more, and the least
# squares minimum is a position — with an error bar that comes from the
# nodes' own reported RSSI uncertainty, never from wishful thinking.

def solve_position(nodes: dict) -> dict:
    obs = []
    for nid, n in nodes.items():
        if not n.get("online") or not n.get("a2",{}).get("anchor"):
            continue
        chain = n.get("chain")
        if chain is None:
            continue
        for pr in n.get("peers", []):
            d, err = pr.get("d"), pr.get("err", 0) or 0.5
            if d is None or d <= 0:
                continue
            obs.append({"node": nid, "chain": float(chain), "d": float(d),
                        "err": max(0.25, float(err)), "who": pr.get("who", "")})

    if not obs:
        return {"method": "none", "n": 0,
                "note": "no node has a ranged station"}

    if len(obs) == 1:
        o = obs[0]
        return {"method": "radius", "n": 1, "who": o["who"],
                "candidates": [round(o["chain"] - o["d"], 2),
                               round(o["chain"] + o["d"], 2)],
                "err": round(o["err"], 2),
                "obs": obs,
                "note": "one node gives a radius, not a position - "
                        "add a second node to resolve it"}

    # weighted 1D least squares over a sensible span of the drift
    lo = min(o["chain"] - o["d"] for o in obs) - 5
    hi = max(o["chain"] + o["d"] for o in obs) + 5
    best_x, best_cost = None, None
    steps = max(200, int((hi - lo) * 20))
    for i in range(steps + 1):
        x = lo + (hi - lo) * i / steps
        cost = sum(((abs(x - o["chain"]) - o["d"]) / o["err"]) ** 2 for o in obs)
        if best_cost is None or cost < best_cost:
            best_cost, best_x = cost, x

    # 1-sigma band: walk out until the cost rises by 1 above the minimum
    def cost_at(x):
        return sum(((abs(x - o["chain"]) - o["d"]) / o["err"]) ** 2 for o in obs)
    step = (hi - lo) / steps
    lo_b = hi_b = best_x
    while lo_b > lo and cost_at(lo_b) - best_cost < 1.0:
        lo_b -= step
    while hi_b < hi and cost_at(hi_b) - best_cost < 1.0:
        hi_b += step

    # Scale the band by the fit quality. The nodes report a sigma derived
    # from RSSI variance alone, which systematically UNDERSTATES the error:
    # it captures noise but not model error - multipath, antenna
    # orientation, a path loss exponent that is only approximately right.
    # When the residual says the ranges disagree by more than their claimed
    # uncertainty, the honest response is to widen the answer, not to
    # report a confident number the data does not support.
    resid = math.sqrt(best_cost / len(obs))
    scale = max(1.0, resid)
    half = (hi_b - lo_b) / 2 * scale

    return {"method": "trilateration", "n": len(obs),
            "who": obs[0]["who"],
            "x": round(best_x, 2),
            "lo": round(best_x - half, 2), "hi": round(best_x + half, 2),
            "err": round(half, 2),
            "resid": round(resid, 2),
            "inflated": round(scale, 2),
            "obs": obs,
            "note": ("chainage from the portal, RSSI path-loss ranging. "
                     "Band widened by the fit residual - RSSI sigma alone "
                     "understates model error.")}





# ---------------------------------------------------------- local cloud ----
# When no MEC is configured, the dashboard still has to show something. This
# builds the point cloud on the Pi itself from the raw scans - and ONLY the
# geometry. There is no hazard classification, no convergence regression, no
# verdict: those are the edge's job and they stay the edge's job. What you
# see in local mode is the measurement, not a conclusion drawn from it.

B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
B64I = {c: i for i, c in enumerate(B64)}


def unpack_scan(data: str):
    """480 base-64 chars -> 360 range bins, 32 mm per count. 255 = no return."""
    out = []
    try:
        for i in range(0, len(data) - 3, 4):
            v = ((B64I[data[i]] << 18) | (B64I[data[i + 1]] << 12) |
                 (B64I[data[i + 2]] << 6) | B64I[data[i + 3]])
            out += [(v >> 16) & 255, (v >> 8) & 255, v & 255]
    except (KeyError, IndexError):
        return []
    return out[:360]


class LocalCloud:
    """A rolling window of recent scans, stacked into a cloud on demand."""

    MAX_SLICES  = 120
    MAX_POINTS  = 2200          # hard budget - see the note in build()

    def __init__(self):
        self.slices = collections.deque(maxlen=self.MAX_SLICES)
        self._cache, self._built = None, 0.0

    def add(self, m):
        bins = unpack_scan(m.get("d", ""))
        if len(bins) < 360:
            return
        self.slices.append({
            "z": float(m.get("z", 0.0)),
            "yaw": float(m.get("yaw", 0.0)), "x":m.get("x",0),"y":m.get("y",0),
            "r": bins,
            "unit": float(m.get("unit", 32)) / 1000.0,
        })

    def build(self):
        """Rebuilt at most once a second and cached.

        The point budget is not cosmetic. The dashboard socket pushes the
        whole snapshot, and an unbounded cloud is megabytes of JSON per
        second - which on a Pi over Wi-Fi means a dashboard that stutters
        and a link that drops telemetry. Stride is chosen per build so the
        cloud stays under budget however many slices have accumulated."""
        now = time.time()
        if self._cache is not None and now - self._built < 1.0:
            return self._cache

        n_sl = max(1, len(self.slices))
        per = max(1, self.MAX_POINTS // n_sl)
        stride = max(2, min(30, 360 // max(1, per)))

        pts, zmin, zmax, nearest = [], None, None, None
        for sl in self.slices:
            yaw = sl["yaw"]
            for b in range(0, 360, stride):
                c = sl["r"][b]
                if c >= 255 or c <= 1:          # no return / too close to trust
                    continue
                d = c * sl["unit"]
                # Bins are in the BODY frame; the world bearing is bin + yaw.
                th = math.radians(b + yaw)
                pts.append([round(sl["x"]+d * math.cos(th), 2),
                            round(sl["y"]+d * math.sin(th), 2),
                            round(sl["z"], 2)])
                if nearest is None or d < nearest:
                    nearest = d
            z = sl["z"]
            zmin = z if zmin is None else min(zmin, z)
            zmax = z if zmax is None else max(zmax, z)
        self._cache = {"cloud": pts, "slices": len(self.slices),
                       "points": len(pts), "stride": stride,
                       "z_min": zmin, "z_max": zmax,
                       "nearest": round(nearest, 2) if nearest else None}
        self._built = now
        return self._cache


LOCAL = {}                      # drone id -> LocalCloud

# ------------------------------------------------------------- MEC link ----
#
# The Pi is ALWAYS the client. Consumer and IoT SIMs sit behind carrier
# grade NAT: the Pi has a private address and nothing on the internet can
# open a connection to it. A design where the MEC polls the ground station
# works perfectly on the bench, where both sit on the lab LAN, and fails
# completely the first time the router runs on its SIM.
#
# So: batch outbound at 5 Hz, poll the analysis back at 1 Hz, and measure
# how long the round trip takes - that number IS the 5G demonstration.

MEC_URL = os.environ.get("GEONETRA_MEC", "").rstrip("/")

class Mec:
    def __init__(self):
        self.q: collections.deque = collections.deque(maxlen=600)
        self.analysis: dict = {}
        self.latency_ms = None
        self.last_ok = 0.0
        self.sent = 0
        self.failed = 0
        self.err = None

    @property
    def online(self):
        return bool(MEC_URL) and (time.time() - self.last_ok) < 5.0

M = Mec()

def _post(url: str, body: bytes, timeout=3.0):
    req = urllib.request.Request(url, data=body,
                                 headers={"Content-Type": "application/x-ndjson"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()

def _get(url: str, timeout=3.0):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode())

async def mec_push():
    """Batch everything the aircraft produced since the last tick and send
    it in one request. One request per batch, not per message - a 10 Hz
    stream of individual POSTs would spend all its time on TCP setup."""
    loop = asyncio.get_running_loop()
    while True:
        await asyncio.sleep(0.2)
        if formation.SIM or not MEC_URL or not M.q:
            continue
        batch = [M.q.popleft() for _ in range(min(len(M.q), 200))]
        body = ("\n".join(json.dumps(m) for m in batch)).encode()
        t0 = time.perf_counter()
        try:
            await loop.run_in_executor(None, _post, MEC_URL + "/ingest", body)
            M.latency_ms = round((time.perf_counter() - t0) * 1000, 1)
            M.last_ok = time.time()
            M.sent += len(batch)
            M.err = None
        except Exception as e:
            M.failed += len(batch)
            M.err = str(e)[:90]

async def mec_pull():
    """Fetch the PROCESSED result. The dashboard renders this, not the raw
    telemetry - the whole point is to show the output, not the input."""
    loop = asyncio.get_running_loop()
    while True:
        await asyncio.sleep(1.0)
        if formation.SIM or not MEC_URL:
            continue
        try:
            M.analysis = await loop.run_in_executor(None, _get, MEC_URL + "/analysis")
            M.last_ok = time.time()
        except Exception as e:
            M.err = str(e)[:90]

def mec_reset():
    if not MEC_URL:
        return False
    try:
        _post(MEC_URL + "/reset", b"")
        return True
    except Exception:
        return False


# --------------------------------------------------- distance to the Pi ----
#
# Same log-distance model the mesh nodes use, applied to the RSSI the
# aircraft's own link board reports for its association with whatever it
# joined. Calibrate P1M on the day with the CALPI command.

PI_P1M = -45.0
PI_N   = 2.2

def rssi_range(rssi):
    if rssi is None or rssi == 0:
        return None, None
    d = 10 ** ((PI_P1M - float(rssi)) / (10 * PI_N))
    err = d * math.log(10) / (10 * PI_N) * 3.0      # 3 dB sigma
    return round(d, 2), round(err, 2)


# ---------------------------------------------------------------- state ----

def blank():
    return {"tel": {}, "gas": {}, "lid": {}, "link": {}, "scan": {}, "cam": {},
            "last_rx": 0.0, "cam_rx": 0.0, "pkts": 0,
            "hist": collections.deque(maxlen=300)}

class State:
    def __init__(self):
        self.d = {k: blank() for k in DRONES}
        self.events = collections.deque(maxlen=80)
        self.peers = {}          # drone id -> (ip, port) of its 5 GHz link board
        self.cams  = {}          # drone id -> ip of its 2.4 GHz camera
        self.nodes = {}          # node id -> latest "node" report + last_rx
        self.node_addr = {}      # node id -> (ip, port), for commands

    def snapshot(self):
        now = time.time()
        out = {}
        for k, v in self.d.items():
            out[k] = {
                "gasAge":now-v["gas"].get("received",0),"scanAge":now-v["scan"].get("received",0),"tel": v["tel"], "gas": v["gas"], "lid": v["lid"],
                "link": v["link"], "scan": v["scan"], "cam": v["cam"],
                "online": (now - v["last_rx"]) < 2.0,
                "cam_online": (now - v["cam_rx"]) < 4.0,
                "pkts": v["pkts"],
                # hist is NOT shipped. It is 300 samples per aircraft, about
                # 34 kB of JSON each, and the dashboard does not read it -
                # at a 10 Hz push that was most of a megabyte a second of
                # link budget spent on nothing. Fetch it from /api/history
                # when you actually want the trace.
            }
        if formation.SIM:
            import base64
            f=formation.pair.frames.get("lidar",{})
            out["gas"].update(gas={"mq4_mv":410,"mq7_mv":255},gasAge=0)
            out["lidar"].update(scan={"d":base64.b64encode(bytes(min(250,round(60/max(.1,abs(math.sin(math.radians(i)))))) for i in range(360))).decode()},scanAge=0)
            if f:
                z=formation.pair.frames["gas"]
                stamp=int(time.monotonic()*1000)
                Q.scan_check(dict(out['lidar']['scan'],pose=1,front=6))
                Q.process(dict(ms=stamp,boot=1,pose=1,range=1,armed=1,x=z['x'],y=0,z=-1,roll=0,pitch=0,
                               speed=.25 if z['active'] else 0,vz=0,alt=1,mq4_mv=410+stamp%7,mq7_mv=255+stamp%5))
                out['gas']['gas'].update(mq4_mv=410+stamp%7,mq7_mv=255+stamp%5)
        nodes = {}
        for k, v in self.nodes.items():
            nodes[k] = {**v["msg"], "online": (now - v["last_rx"]) < 7.0}
        # distance from the aircraft to the Pi, from its own link RSSI
        for k, v in out.items():
            d, e = rssi_range(v.get("link", {}).get("rssi"))
            v["dist_pi"] = d
            v["dist_pi_err"] = e

        # nearest mesh node and its range
        near = None
        for nid, n in nodes.items():
            if not n.get("online") or not n.get("a2",{}).get("anchor"):
                continue
            for pr in n.get("peers", []):
                if pr.get("d") is None:
                    continue
                if near is None or pr["d"] < near["d"]:
                    near = {"node": nid, "d": pr["d"], "err": pr.get("err"),
                            "chain": n.get("chain"), "who": pr.get("who")}

        # Local reconstruction is only built when the edge is not doing it,
        # so the two can never disagree on screen.
        local = {}
        if not M.online:
            for did, lc in LOCAL.items():
                local[did] = lc.build()

        return {"quality":Q.snapshot(),"recovery":recovery.status,"formation":formation.pair.snapshot(),"drones": out,
                "local": local,
                "nodes": nodes,
                "nearest_node": near,
                "fix": solve_position(nodes),
                "mec": {"url": MEC_URL or None, "online": M.online,
                        "latency_ms": M.latency_ms, "sent": M.sent,
                        "failed": M.failed, "queued": len(M.q),
                        "err": M.err,
                        "analysis": M.analysis},
                "events": list(self.events),
                "peers": {k: a[0] for k, a in self.peers.items()},
                "cams": dict(self.cams)}

S = State()
clients: set[WebSocket] = set()

# ------------------------------------------------------------- udp side ----

_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
_sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)

def send_to(target_id: str, text: str) -> bool:
    """Send one command to one aircraft's link board, or to one node."""
    addr = S.peers.get(target_id) or S.node_addr.get(target_id)
    if formation.SIM or not addr:
        return False
    _sock.sendto(text.encode(), (addr[0], 9001))
    return True

def send_all(text: str) -> int:
    """Every link board AND every node. Nodes relay downstream, so a
    command reaches a drone that sits behind a node even when the ground
    station has never heard from that drone directly."""
    targets = set(S.peers) | set(S.node_addr)
    return sum(1 for d in targets if send_to(d, text))

class Ingest(asyncio.DatagramProtocol):
    def connection_made(self, transport):
        print("[udp] listening on 0.0.0.0:9000")

    def datagram_received(self, data, addr):
        for line in data.decode("utf-8", "replace").splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                m = json.loads(line)
            except json.JSONDecodeError:
                continue
            try:self.handle(m, addr)
            except (TypeError,ValueError,AttributeError,OverflowError):continue

    def handle(self, m, addr):
        if not isinstance(m,dict):return
        did = m.get("id")
        if not isinstance(did,str) or not did.isalnum() or len(did)>12:return
        t = m.get("t")

        if t=="history":
            S.events.appendleft(dict(t="history",id=did,kind="delayed",msg=m.get("record"),ts=time.strftime("%H:%M:%S")))
            return
        # ---- mesh nodes -------------------------------------------------
        if t == "node":
            if did in DRONES:return
            stamp=m.get("a2",{})
            old=S.nodes.get(did,{}).get("msg",{}).get("a2",{})
            if old and (stamp.get("boot",0),stamp.get("ms",0)) <= (old.get("boot",0),old.get("ms",0)):return
            if not stamp.get("anchor"):m.update(chain=None, peers=[])
            m["diagnostics"]=Q.node(m)
            S.nodes[did] = {"msg": m, "last_rx": time.time()}
            if S.node_addr.get(did) != addr:
                S.node_addr[did] = addr
                print(f"[udp] node {did} at {addr[0]} "
                      f"(chainage {m.get('chain')} m, {m.get('band')})")
                send_to(did, "HELLO")
            return

        # A node pings for its own RTT figure just like a link board does.
        if t == "ping" and did in S.node_addr:
            send_to(did, f"PONG {m.get('us', 0)}")
            return

        # Events can come from a node as well as an aircraft.
        if t == "evt" and did not in S.d:
            m["ts"] = time.strftime("%H:%M:%S")
            S.events.appendleft(m)
            print(f"[evt] {did}: {m.get('kind')} - {m.get('msg')}")
            return

        if did not in S.d:
            return
        v = S.d[did]

        # The camera has its own radio and its own address. It is a second
        # source for the same aircraft id, so it must never be recorded as
        # that aircraft's link board - commands would go to the camera.
        if t == "cam":
            m["ip"]=addr[0]
            v["cam"] = m
            v["cam_rx"] = time.time()
            if S.cams.get(did) != addr[0]:
                S.cams[did] = addr[0]
                print(f"[udp] {did} camera at {addr[0]} (2.4 GHz)")
            return

        if S.peers.get(did) != addr:
            S.peers[did] = addr
            print(f"[udp] {did} link board at {addr[0]}")
            send_to(did, "HELLO")

        v["last_rx"] = time.time()
        v["pkts"] += 1

        # Everything the MEC needs to do its job goes up. Telemetry and
        # link stats stay local - the edge does not need to know our RSSI.
        if t=="scan" and did=="lidar":Q.scan_check(m)
        if t=="gas":
            if did!="gas":return
            assessment=Q.process(dict(m))
            if not assessment:return
            m["quality"]=assessment
        if t=="scan" and (not m.get("pose") or len(m.get("d",""))!=480):return
        if t in ("scan", "gas"):
            M.q.append(m)

        if t == "ping":
            # reply immediately, in software - this is the RTT being measured
            send_to(did, f"PONG {m.get('us', 0)}")
        elif t == "tel":
            v["tel"] = m
            v["hist"].append({
                "ts": round(time.time(), 2),
                "alt": m.get("alt", 0), "roll": m.get("roll", 0),
                "pitch": m.get("pitch", 0), "vbat": m.get("vbat", 0),
                "mq4_mv": v["gas"].get("mq4_mv"), "mq7_mv": v["gas"].get("mq7_mv"),
                "near": v["lid"].get("near", 0),
            })
        elif t == "gas":  v["gas"] = dict(m,received=time.time())
        elif t == "lid":  v["lid"] = m
        elif t == "link": v["link"] = m
        elif t == "scan":
            v["scan"] = dict(m,received=time.time())
            LOCAL.setdefault(did, LocalCloud()).add(m)
        elif t == "evt":
            m["ts"] = time.strftime("%H:%M:%S")
            S.events.appendleft(m)
            print(f"[evt] {did}: {m.get('kind')} - {m.get('msg')}")

# ------------------------------------------------------------- web side ----

app = FastAPI()
formation.attach(app)
recovery.attach(app,formation.TOKEN)
ALLOWED={"VENTTEST","CAL1M","STATUS","FLUSH"}

@app.get("/", response_class=HTMLResponse)
async def index():
    return (HERE / "dashboard.html").read_text()

@app.get("/api/state")
async def api_state():
    return JSONResponse(S.snapshot())

@app.post("/api/cmd/{target}/{cmd}")
async def api_cmd(target: str, cmd: str, request: Request):
    if formation.SIM or not formation.TOKEN or not formation.secrets.compare_digest(request.headers.get("x-operator","").encode(),formation.TOKEN.encode()):
        return JSONResponse({"ok":False,"err":"Operator token required"},403)
    cmd, target = cmd.upper(), target.lower()
    if cmd not in ALLOWED:
        return JSONResponse({"ok": False, "err": "unknown command"}, 400)
    if target.upper() not in S.node_addr:
        return JSONResponse({"ok": False, "err": "unknown target"}, 400)

    wire = f"{target.upper()}:{cmd}"
    reps = 1
    dest = target if target in DRONES else target.upper()
    sent = 0
    for _ in range(reps):
        sent = send_all(wire) if target == "all" else int(send_to(dest, wire))
    return JSONResponse({"ok": sent > 0, "cmd": wire, "reached": sent,
                         "err": None if sent else "no link board seen yet"})

@app.get("/api/history")
async def api_history():
    """The rolling per-aircraft trace, on demand rather than in every push."""
    return JSONResponse({k: list(v["hist"]) for k, v in S.d.items()})


@app.post("/api/mec/reset")
async def api_mec_reset():
    if formation.SIM:return JSONResponse({"ok":False})
    ok = mec_reset()
    return JSONResponse({"ok": ok, "err": None if ok else "no MEC configured"})


@app.websocket("/ws")
async def ws(sock: WebSocket):
    await sock.accept()
    clients.add(sock)
    try:
        await sock.send_text(json.dumps(S.snapshot()))
        while True:
            await sock.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        clients.discard(sock)

async def pusher():
    """Telemetry at 10 Hz, point cloud at 2 Hz.

    Numbers need to feel live; a few thousand points do not, and shipping
    them ten times a second is how you saturate the Pi's uplink with data
    nobody can see change."""
    tick = 0
    while True:
        await asyncio.sleep(0.1)
        if not clients:
            continue
        tick += 1
        snap = S.snapshot()
        if tick % 5:
            snap.pop("local", None)
        payload = json.dumps(snap)
        for c in list(clients):
            try:
                await c.send_text(payload)
            except Exception:
                clients.discard(c)

@app.on_event("startup")
async def startup():
    loop = asyncio.get_running_loop()
    if not formation.SIM: await loop.create_datagram_endpoint(
        Ingest, local_addr=("0.0.0.0", 9000), allow_broadcast=True)
    if not formation.SIM:await recovery.start(formation.IPS)
    loop.create_task(formation.runner())
    loop.create_task(pusher())
    loop.create_task(mec_push())
    loop.create_task(mec_pull())
    print(f"[mec] {MEC_URL or 'NOT CONFIGURED - set GEONETRA_MEC'}")

# ------------------------------------------------------------------ main ---

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--mec", help="MEC base URL, e.g. http://10.1.2.3:8100")
    a = ap.parse_args()
    if a.mec:
        MEC_URL = a.mec.rstrip("/")
    print("GeoNetra ground station - gas + lidar + camera")
    print(f"  dashboard  http://0.0.0.0:{a.port}/")
    print( "  telemetry  udp/9000    commands  udp/9001")
    uvicorn.run(app, host="0.0.0.0", port=a.port, log_level="warning")
