"""GeoNetra v7. Experimental pose-registered geometry and raw gas telemetry."""
import argparse, math, time, collections
from typing import List, Dict, Any

import numpy as np
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

# ----------------------------------------------------------- thresholds ----
# Every number here is defensible. None of them is a load calculation:
# there is no material data and no support geometry in this sensor set, so
# a structural verdict of that kind would be fabrication. These are the
# things a mine inspector actually looks at first.

CLEAR_WARN_M   = 1.20      # narrowest opposing pair a person + kit fits through
CLEAR_CRIT_M   = 0.80
ROUGH_WARN_M   = 0.08      # scatter about a bearing's fit: spall / fallen block
ROUGH_CRIT_M   = 0.18
CONV_WARN_PCT  = -8.0      # cross-section area change, % per metre of height
CONV_CRIT_PCT  = -18.0
TILT_REJECT_DEG = 12.0     # projection error beyond this exceeds sensor resolution

B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
B64I = {c: i for i, c in enumerate(B64)}


# ---------------------------------------------------------------- store ----

class Session:
    def __init__(self):
        self.reset()

    def reset(self):
        self.slices: List[Dict[str, Any]] = []   # accepted scans
        self.rejected = 0
        self.gas_hist = collections.deque(maxlen=600)
        self.first_seen = time.time()
        self.last_ingest = 0.0
        self.msgs = 0
        self.analysis: Dict[str, Any] = {"state": "waiting for data"}
        self.compute_ms = 0.0

S = Session()


def decode_scan(d: str, unit: int) -> np.ndarray:
    """480 base64 chars -> 360 ranges in metres. 255 means no return."""
    raw = np.full(360, np.nan)
    o = 0
    for i in range(0, len(d) - 3, 4):
        v = (B64I.get(d[i], 0) << 18) | (B64I.get(d[i+1], 0) << 12) \
            | (B64I.get(d[i+2], 0) << 6) | B64I.get(d[i+3], 0)
        for shift in (16, 8, 0):
            if o >= 360:
                break
            b = (v >> shift) & 255
            raw[o] = np.nan if b == 255 else b * unit / 1000.0
            o += 1
    return raw


# ------------------------------------------------------------- analysis ----

def analyse() -> Dict[str, Any]:
    t0 = time.perf_counter()
    out: Dict[str, Any] = {
        "ts": time.time(),
        "slices_used": len(S.slices),
        "slices_rejected": S.rejected,
    }

    # ---------- 1. build the cloud ----------
    pts, cols = [], []
    findings = []
    heights, areas = [], []
    struct_level = 0            # 0 safe, 1 caution, 2 unsafe
    clearance_min = None

    if len(S.slices) >= 3:
        for sl in S.slices:
            r = sl["r"]                       # 360 ranges, m
            z = sl["z"]
            good = ~np.isnan(r)
            if good.sum() < 60:
                continue

            # cross-section area by the polar shoelace, from valid samples only
            ang = np.deg2rad(np.arange(360))
            rr = np.where(good, r, 0.0)
            area = 0.5 * float(np.sum(rr[good] ** 2)) * math.radians(1.0)
            heights.append(z)
            areas.append(area)

            # narrowest opposing pair at this height
            opp = np.full(180, np.nan)
            for a in range(180):
                if good[a] and good[a + 180]:
                    opp[a] = r[a] + r[a + 180]
            if np.any(~np.isnan(opp)):
                cmin = float(np.nanmin(opp))
                clearance_min = cmin if clearance_min is None else min(clearance_min, cmin)

            # points, classified by the local opposing clearance
            for a in range(360):
                if not good[a]:
                    continue
                pair = opp[a] if a < 180 else opp[a - 180]
                if np.isnan(pair):
                    cls = 0
                elif pair < CLEAR_CRIT_M:
                    cls = 2
                elif pair < CLEAR_WARN_M:
                    cls = 1
                else:
                    cls = 0
                th = ang[a]
                pts.append([round(sl["x"]+float(r[a] * math.cos(th)), 3),
                            round(sl["y"]+float(r[a] * math.sin(th)), 3),
                            round(float(z), 3)])
                cols.append(cls)

        # ---------- 2. convergence ----------
        stationary=all(math.hypot(t["x"]-sl["x"],t["y"]-sl["y"])<0.15 for t in S.slices)
        if stationary and len(heights) >= 6 and (max(heights) - min(heights)) > 0.15:
            h = np.array(heights); ar = np.array(areas)
            slope, intercept = np.polyfit(h, ar, 1)
            mean_area = float(np.mean(ar))
            conv_pct = float(slope / mean_area * 100.0) if mean_area > 0 else 0.0
            out["convergence_pct_per_m"] = round(conv_pct, 2)
            if conv_pct <= CONV_CRIT_PCT:
                struct_level = max(struct_level, 2)
                findings.append({"code": "CONVERGENCE", "sev": 2,
                                 "value": round(conv_pct, 1), "limit": CONV_CRIT_PCT,
                                 "text": f"cross-section closing at {conv_pct:.1f} %/m "
                                         f"(critical below {CONV_CRIT_PCT} %/m)"})
            elif conv_pct <= CONV_WARN_PCT:
                struct_level = max(struct_level, 1)
                findings.append({"code": "CONVERGENCE", "sev": 1,
                                 "value": round(conv_pct, 1), "limit": CONV_WARN_PCT,
                                 "text": f"cross-section closing at {conv_pct:.1f} %/m"})

        # ---------- 3. roughness, per bearing ----------
        if stationary and len(S.slices) >= 6:
            M = np.vstack([s["r"] for s in S.slices])          # (n_slices, 360)
            Z = np.array([s["z"] for s in S.slices])
            worst_b, worst_v = -1, 0.0
            for b in range(360):
                col = M[:, b]
                ok = ~np.isnan(col)
                if ok.sum() < 5:
                    continue
                if np.ptp(Z[ok]) > 0.05:
                    k, c = np.polyfit(Z[ok], col[ok], 1)
                    resid = col[ok] - (k * Z[ok] + c)
                else:
                    resid = col[ok] - col[ok].mean()
                sd = float(np.std(resid))
                if sd > worst_v:
                    worst_v, worst_b = sd, b
            out["roughness_m"] = round(worst_v, 3)
            out["roughness_bearing"] = worst_b
            if worst_v >= ROUGH_CRIT_M:
                struct_level = max(struct_level, 2)
                findings.append({"code": "SURFACE", "sev": 2,
                                 "value": round(worst_v, 3), "limit": ROUGH_CRIT_M,
                                 "text": f"{worst_v*100:.0f} cm of scatter at bearing "
                                         f"{worst_b} deg - possible spall or fallen block"})
            elif worst_v >= ROUGH_WARN_M:
                struct_level = max(struct_level, 1)
                findings.append({"code": "SURFACE", "sev": 1,
                                 "value": round(worst_v, 3), "limit": ROUGH_WARN_M,
                                 "text": f"{worst_v*100:.0f} cm of scatter at bearing {worst_b} deg"})

    # ---------- 4. clearance ----------
    if clearance_min is not None:
        out["clearance_m"] = round(clearance_min, 2)
        if clearance_min < CLEAR_CRIT_M:
            struct_level = max(struct_level, 2)
            findings.append({"code": "CLEARANCE", "sev": 2,
                             "value": round(clearance_min, 2), "limit": CLEAR_CRIT_M,
                             "text": f"narrowest opening {clearance_min:.2f} m - "
                                     f"below the {CLEAR_CRIT_M} m a person with "
                                     f"equipment needs"})
        elif clearance_min < CLEAR_WARN_M:
            struct_level = max(struct_level, 1)
            findings.append({"code": "CLEARANCE", "sev": 1,
                             "value": round(clearance_min, 2), "limit": CLEAR_WARN_M,
                             "text": f"narrowest opening {clearance_min:.2f} m"})

    # MQ boards return raw divider voltage only.
    gas=S.gas_hist[-1] if S.gas_hist and time.time()-S.gas_hist[-1]["t"]<2 else None
    level=struct_level
    verdict="EXPERIMENTAL / NO ENTRY ASSESSMENT"
    out.update({
        "cloud": pts[::max(1, len(pts) // 4000)],
        "cloud_class": cols[::max(1, len(cols) // 4000)],
        "cloud_points": len(pts),
        "findings": sorted(findings, key=lambda f: -f["sev"]),
        "structural_level": struct_level,
        "gas_level":None,"gas":gas,
        "level": level,
        "verdict": verdict,
        "scope": ("Geometry and atmosphere only. No material data, no support "
                  "geometry, no strain measurement - this is not a load "
                  "assessment."),
        "state": "ok" if pts else "insufficient data",
    })
    S.compute_ms = (time.perf_counter() - t0) * 1000.0
    out["compute_ms"] = round(S.compute_ms, 1)
    return out


# ------------------------------------------------------------------ app ----

app = FastAPI(title="GeoNetra MEC")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                   allow_headers=["*"])


@app.post("/ingest")
async def ingest(req: Request):
    """NDJSON or a JSON array of the same messages the drones emit."""
    body = (await req.body()).decode("utf-8", "replace")
    msgs = []
    body = body.strip()
    if body.startswith("["):
        import json
        msgs = json.loads(body)
    else:
        import json
        for line in body.splitlines():
            line = line.strip()
            if line.startswith("{"):
                try:
                    msgs.append(json.loads(line))
                except json.JSONDecodeError:
                    pass

    now = time.time()
    for m in msgs:
        S.msgs += 1
        t = m.get("t")
        if t == "scan":
            # Reject a banked slice. A tilted plane is not a horizontal
            # section, and above 12 deg the projection error at 4 m exceeds
            # the sensor's own resolution - the slice is worth less than
            # nothing because it drags the fitted band.
            if not m.get("pose") or len(m.get("d",""))!=480 or abs(m.get("roll", 0)) > TILT_REJECT_DEG or \
               abs(m.get("pitch", 0)) > TILT_REJECT_DEG:
                S.rejected += 1
                continue
            r = decode_scan(m.get("d", ""), m.get("unit", 32))
            # Yaw-stabilise so a turning aircraft does not smear the walls.
            # Scan bins are in the BODY frame: world_angle = body_angle + yaw,
            # so the world-aligned array is the body array rolled FORWARD by
            # yaw. Getting this sign wrong turns a room into a starburst.
            yaw = int(round(m.get("yaw", 0))) % 360
            r = np.roll(r, yaw)
            S.slices.append({"x":float(m["x"]), "y":float(m["y"]), "z": float(m.get("z", 0)), "r": r, "t": now})
            # Cap the working set. The geometry pass is O(slices x 360) in
            # Python; past ~150 slices the once-a-second recompute starts
            # eating the second. A 1 m sweep at 2 Hz gives well under that.
            if len(S.slices) > 150:
                S.slices = S.slices[-150:]
        elif t == "gas":
            S.gas_hist.append(dict(t=now,mq4_mv=m.get("mq4_mv"),mq7_mv=m.get("mq7_mv"),quality=m.get("quality"),cal=False))
    S.last_ingest = now
    return {"ok": True, "accepted": len(msgs), "slices": len(S.slices)}


@app.get("/analysis")
async def analysis():
    return JSONResponse(S.analysis)


@app.get("/health")
async def health():
    return {"ok": True, "msgs": S.msgs, "slices": len(S.slices),
            "age_s": round(time.time() - S.last_ingest, 1) if S.last_ingest else None,
            "compute_ms": round(S.compute_ms, 1)}


@app.post("/reset")
async def reset():
    S.reset()
    return {"ok": True}


async def loop():
    """Recompute on a timer, not per message. A 7 Hz scan stream would
    otherwise trigger the full geometry pass seven times a second for a
    cloud that has grown by 360 points."""
    import asyncio
    while True:
        await asyncio.sleep(1.0)
        try:
            S.analysis = analyse()
        except Exception as e:      # never let one bad batch stop the service
            S.analysis = {"state": "error", "error": str(e)}


@app.on_event("startup")
async def startup():
    import asyncio
    asyncio.get_running_loop().create_task(loop())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8100)
    a = ap.parse_args()
    print(f"GeoNetra MEC analytics on :{a.port}")
    print("  POST /ingest   GET /analysis   GET /health   POST /reset")
    uvicorn.run(app, host="0.0.0.0", port=a.port, log_level="warning")
