#!/usr/bin/env python3
"""Frame-accurate 9:16 renderer: JPEG CDP screenshots piped directly to ffmpeg.

About 6x faster than writing PNG frames to disk (~0.16s/frame at 1080x1920).
Requires websocket-client (pip install websocket-client) and Edge/Chrome.
"""
import argparse
import base64
import json
import pathlib
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

import websocket

WIN_EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
WIN_CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
WIN_CHROME_X86 = r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"


def find_browser(explicit=None):
    if explicit and pathlib.Path(explicit).exists():
        return explicit
    candidates = [
        shutil.which("msedge"), shutil.which("microsoft-edge"),
        shutil.which("google-chrome"), shutil.which("chromium"),
        shutil.which("chromium-browser"),
        WIN_EDGE, WIN_CHROME, WIN_CHROME_X86,
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/usr/bin/microsoft-edge", "/usr/bin/google-chrome", "/usr/bin/chromium",
    ]
    for p in candidates:
        if p and pathlib.Path(p).exists():
            return p
    raise FileNotFoundError("No Edge/Chrome/Chromium binary found; pass --browser")


def find_ffmpeg():
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise FileNotFoundError("ffmpeg not found in PATH; install ffmpeg first")


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def wait_for_ws(port, timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/json" % port, timeout=2) as r:
                pages = [t for t in json.load(r) if t.get("type") == "page"]
            if pages:
                return pages[0]["webSocketDebuggerUrl"]
        except Exception:
            pass
        time.sleep(0.3)
    raise TimeoutError("CDP endpoint did not become ready")


class CDP:
    def __init__(self, ws_url):
        self.ws = websocket.create_connection(ws_url, timeout=30, suppress_origin=True)
        self.mid = 0

    def call(self, method, params=None):
        self.mid += 1
        mid = self.mid
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        while True:
            data = json.loads(self.ws.recv())
            if data.get("id") == mid:
                if "error" in data:
                    raise RuntimeError(str(data["error"]))
                return data.get("result", {})

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass


def evaluate(cdp, expression):
    res = cdp.call("Runtime.evaluate", {
        "expression": expression, "returnByValue": True, "awaitPromise": True,
    })
    if res.get("exceptionDetails"):
        raise RuntimeError(str(res["exceptionDetails"]))
    return res.get("result", {}).get("value")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--html", required=True)
    ap.add_argument("--audio", default=None, help="Narration MP3; omit together with --no-audio")
    ap.add_argument("--no-audio", action="store_true", help="Render a silent video with no audio track")
    ap.add_argument("--duration", type=float, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--fps", type=int, default=12)
    ap.add_argument("--quality", type=int, default=92)
    ap.add_argument("--crf", type=int, default=18)
    ap.add_argument("--browser", default=None)
    args = ap.parse_args()

    html = pathlib.Path(args.html).resolve()
    if args.no_audio:
        audio = None
    elif args.audio:
        audio = pathlib.Path(args.audio).resolve()
    else:
        raise ValueError("Pass --audio or --no-audio")
    out = pathlib.Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = find_ffmpeg()
    total = int(round(args.duration * args.fps))

    port = free_port()
    profile = tempfile.mkdtemp(prefix="wb-fast-")
    browser = subprocess.Popen([
        find_browser(args.browser), "--headless=new", "--disable-gpu",
        "--hide-scrollbars", "--no-first-run", "--no-default-browser-check",
        "--remote-debugging-port=" + str(port), "--user-data-dir=" + profile,
        "--window-size=1080,1920", "--force-device-scale-factor=1", "about:blank",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    ff = None
    try:
        cdp = CDP(wait_for_ws(port))
        cdp.call("Page.enable")
        cdp.call("Runtime.enable")
        cdp.call("Emulation.setDeviceMetricsOverride", {
            "width": 1080, "height": 1920, "deviceScaleFactor": 1, "mobile": False,
        })
        cdp.call("Page.navigate", {"url": html.as_uri()})
        time.sleep(1.5)
        evaluate(cdp, """
          window.__wbFreeze = function(t) {
            if (typeof window.__wbSeek === 'function') window.__wbSeek(t);
            document.getAnimations().forEach(function(a) {
              try { a.pause(); a.currentTime = t * 1000; } catch (e) {}
            });
          }; true;
        """)
        cmd = [
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", str(args.fps), "-i", "-",
        ]
        if audio is not None:
            cmd += [
                "-i", str(audio),
                "-map", "0:v:0", "-map", "1:a:0",
                "-filter:a", "apad,atrim=duration=%.3f" % args.duration,
                "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
            ]
        else:
            cmd += ["-map", "0:v:0", "-an"]
        cmd += [
            "-c:v", "libx264", "-preset", "medium", "-crf", str(args.crf), "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", "-shortest", str(out),
        ]
        ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        t0 = time.time()
        for i in range(total):
            evaluate(cdp, "window.__wbFreeze(%f); true" % (i / args.fps))
            shot = cdp.call("Page.captureScreenshot", {
                "format": "jpeg", "quality": args.quality,
                "fromSurface": True, "captureBeyondViewport": False,
            })
            ff.stdin.write(base64.b64decode(shot["data"]))
            if (i + 1) % 240 == 0:
                print("frames %d/%d elapsed %.1fs" % (i + 1, total, time.time() - t0), flush=True)
        ff.stdin.close()
        rc = ff.wait()
        if rc != 0:
            raise RuntimeError("ffmpeg failed with code %d" % rc)
        cdp.close()
        print("done:", out, "elapsed %.1fs" % (time.time() - t0), flush=True)
    finally:
        if ff and ff.poll() is None:
            ff.kill()
        browser.terminate()
        try:
            browser.wait(timeout=10)
        except Exception:
            pass


if __name__ == "__main__":
    main()
