#!/usr/bin/env python3
"""
GeoNetra — ESP32-CAM test, standalone.

Answers the two questions the dashboard cannot separate for you:

    1. Is the camera's UDP announce reaching this machine?
    2. Can this machine actually pull frames from the camera?

Those fail for completely different reasons, and the dashboard shows the
same blank rectangle either way. This tool tests them one at a time and
tells you which half is broken.

    python3 camtest.py                      # listen for an announce, then probe
    python3 camtest.py --probe 10.89.66.77  # skip the announce, probe directly
    python3 camtest.py --seconds 20         # watch for longer

Nothing but the standard library. Runs on the Pi or your laptop.
"""
import argparse
import json
import socket
import struct
import sys
import time
import urllib.error
import urllib.request

ANNOUNCE_PORT = 9000
DEFAULT_STREAM_PORT = 81


def my_lan_ip():
    """The address other machines can actually reach us on.

    gethostbyname(gethostname()) is useless on Debian - it returns 127.0.1.1
    from /etc/hosts. Opening a UDP socket towards somewhere else and asking
    the kernel which local address it picked gives the real one, and sends
    no packets doing it."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 1))
        return s.getsockname()[0]
    except OSError:
        return "unknown"
    finally:
        s.close()


# ------------------------------------------------------------------ output --
class C:
    OK, BAD, WARN, DIM, B, X = (
        "\033[32m", "\033[31m", "\033[33m", "\033[90m", "\033[1m", "\033[0m")


def ok(msg):    print(f"{C.OK}  PASS{C.X}  {msg}")
def bad(msg):   print(f"{C.BAD}  FAIL{C.X}  {msg}")
def warn(msg):  print(f"{C.WARN}  ....{C.X}  {msg}")
def info(msg):  print(f"{C.DIM}        {msg}{C.X}")
def head(msg):  print(f"\n{C.B}{msg}{C.X}")


# ------------------------------------------------------------------- part 1 --
def listen_for_announce(port, seconds):
    """The camera sends {"t":"cam",...} to the ground station every second."""
    head(f"1. Listening on udp/{port} for the camera's announce "
         f"({seconds} s)")

    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("0.0.0.0", port))
    except OSError as e:
        bad(f"cannot bind udp/{port}: {e}")
        info("The ground station is probably already running and holding it.")
        info("Stop it first:  pkill -f gs_server.py")
        info("Or skip this half:  python3 camtest.py --probe <camera-ip>")
        return None
    s.settimeout(1.0)

    deadline = time.time() + seconds
    seen, others, other = {}, {}, 0
    while time.time() < deadline:
        try:
            data, addr = s.recvfrom(2048)
        except socket.timeout:
            print(".", end="", flush=True)
            continue
        try:
            m = json.loads(data.decode(errors="replace").strip())
        except json.JSONDecodeError:
            continue
        if m.get("t") != "cam":
            # Not the camera - but worth knowing it arrived, because it
            # proves the port is reachable from the network.
            other += 1
            others[addr[0]] = f"t={m.get('t')} id={m.get('id')}"
            continue
        print()
        seen = {"msg": m, "from": addr[0]}
        break
    print()
    s.close()

    if not seen:
        bad("no announce arrived")
        if other:
            info(f"BUT {other} other UDP packet(s) DID arrive on this port:")
            for src, txt in sorted(others.items())[:4]:
                info(f"  from {src}: {txt[:70]}")
            info("So the port and the network are fine - it is the CAMERA")
            info("that is not sending here.")
        else:
            info("Nothing at all arrived on this port - not even from the")
            info("drones. Check the camera is powered and on this network.")
        info("Either the camera is not sending, or it is sending somewhere")
        info("else. Check, in this order:")
        info("  * the camera's serial output shows it joined the network")
        info("  * GS_IP in drone_cam.ino is THIS machine's address")
        info("  * camera and this machine share the first three octets")
        info("  * if GS_IP is \"\", the hotspot is probably eating broadcast")
        return None

    m, src = seen["msg"], seen["from"]
    ok(f"announce from {src}")
    info(f"reports id     {m.get('id')}")
    info(f"reports ip     {m.get('ip')}   rssi {m.get('rssi')} dBm")
    info(f"stream url     {m.get('url')}")
    info(f"frames sent    {m.get('frames')}   viewers {m.get('viewers')}")

    if m.get("ip") and m["ip"] != src:
        warn(f"the camera says it is {m['ip']} but the packet came from {src}")
        info("Two interfaces, or a NAT in the way. Use the source address.")
    return m


# ------------------------------------------------------------------- part 2 --
def jpeg_size(buf):
    """Pull width/height out of a JPEG's SOF marker. Proof we got a real
    frame and not an error page with a .jpg content type."""
    i = 2
    while i + 9 < len(buf):
        if buf[i] != 0xFF:
            i += 1
            continue
        marker = buf[i + 1]
        if marker in (0xC0, 0xC1, 0xC2, 0xC3):
            h, w = struct.unpack(">HH", buf[i + 5:i + 9])
            return w, h
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        seg = struct.unpack(">H", buf[i + 2:i + 4])[0]
        i += 2 + seg
    return None


def probe_stream(url, seconds):
    """Pull the MJPEG stream and count real frames."""
    head(f"2. Pulling frames from {url} ({seconds} s)")

    try:
        r = urllib.request.urlopen(url, timeout=6)
    except urllib.error.HTTPError as e:
        bad(f"HTTP {e.code} from the camera")
        return False
    except Exception as e:
        bad(f"cannot connect: {e}")
        info("The camera is not reachable from this machine. Check:")
        info("  * are you on the same network as the camera?")
        info("  * does http://<camera-ip>/ answer at all?")
        info("  * the camera browns out when streaming on a weak 5 V supply")
        return False

    ctype = r.headers.get("Content-Type", "")
    info(f"content-type   {ctype}")
    if "multipart" not in ctype.lower():
        warn("not a multipart stream - this may be a single still, not MJPEG")

    frames, total, first_dims = 0, 0, None
    buf = b""
    start = time.time()
    r.fp.raw._sock.settimeout(2.0) if hasattr(r.fp, "raw") else None

    try:
        while time.time() - start < seconds:
            chunk = r.read(4096)
            if not chunk:
                break
            buf += chunk
            # Frames are delimited by the JPEG start/end markers themselves,
            # which is more robust than trusting the boundary string.
            while True:
                a = buf.find(b"\xff\xd8")
                b = buf.find(b"\xff\xd9", a + 2) if a >= 0 else -1
                if a < 0 or b < 0:
                    break
                frame = buf[a:b + 2]
                buf = buf[b + 2:]
                frames += 1
                total += len(frame)
                if first_dims is None:
                    first_dims = jpeg_size(frame)
    except KeyboardInterrupt:
        pass
    except Exception as e:
        if frames == 0:
            bad(f"stream died before the first frame: {e}")
            return False
        warn(f"stream ended early: {e}")

    elapsed = max(0.001, time.time() - start)
    if frames == 0:
        bad("connected, but not one complete frame arrived")
        info("The camera is serving something that is not JPEG frames.")
        info("Check its serial output for camera init errors.")
        return False

    fps = frames / elapsed
    avg = total / frames
    ok(f"{frames} frames in {elapsed:.1f} s")
    info(f"frame rate     {fps:.1f} fps")
    info(f"average size   {avg/1024:.1f} kB")
    info(f"bit rate       {total*8/elapsed/1000:.0f} kbit/s")
    if first_dims:
        info(f"resolution     {first_dims[0]} x {first_dims[1]}")

    if fps < 3:
        warn("under 3 fps - weak signal, or the board has no PSRAM")
    if avg > 40_000:
        warn("frames are large; consider a lower quality setting")
    return True


# --------------------------------------------------------------------- main --
def main():
    ap = argparse.ArgumentParser(description="Test an ESP32-CAM end to end.")
    ap.add_argument("--probe", metavar="IP",
                    help="skip the announce, probe this camera directly")
    ap.add_argument("--port", type=int, default=DEFAULT_STREAM_PORT,
                    help=f"stream port (default {DEFAULT_STREAM_PORT})")
    ap.add_argument("--announce-port", type=int, default=ANNOUNCE_PORT)
    ap.add_argument("--seconds", type=int, default=10,
                    help="how long to listen, and how long to pull frames")
    a = ap.parse_args()

    print(f"{C.B}GeoNetra ESP32-CAM test{C.X}")
    ip = my_lan_ip()
    print(f"{C.DIM}this machine: {ip}{C.X}")
    if not a.probe:
        print(f"{C.DIM}GS_IP in drone_cam.ino must be exactly: "
              f"{C.X}{C.B}{ip}{C.X}")

    url = None
    if a.probe:
        url = f"http://{a.probe}:{a.port}/stream"
        info(f"skipping the announce test (--probe {a.probe})")
    else:
        m = listen_for_announce(a.announce_port, a.seconds)
        if m:
            url = m.get("url") or f"http://{m.get('ip')}:{a.port}/stream"

    if not url:
        head("Result")
        bad("cannot continue without a camera address")
        info("Find it on the camera's serial output, then:")
        info("  python3 camtest.py --probe <that-address>")
        sys.exit(1)

    good = probe_stream(url, a.seconds)

    head("Result")
    if good:
        ok("the camera works and this machine can see it")
        if not a.probe:
            info("Both halves pass. If the dashboard is still blank, the")
            info("problem is the BROWSER reaching the camera - check the")
            info("laptop is on the same network, not just the Pi.")
        else:
            info("Stream is fine. If the dashboard shows nothing, run again")
            info("without --probe to test the announce half.")
    else:
        bad("the camera is not serving frames to this machine")
    sys.exit(0 if good else 1)


if __name__ == "__main__":
    main()
