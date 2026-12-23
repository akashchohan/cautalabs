"""Makes every form of Cauta's logo from the three originals in this folder.

.venv/bin/python brand/make.py folder [icon] [still]    "icon" also gives the iPhone app its new icon, "still" leaves out the movies

Originals: cauta-ring.js (the living ring), cauta-name.svg (the name), and the ring's sum in threads() below.
It needs Chrome (drawn unseen) and ffmpeg.
"""

import asyncio
import base64
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import aiohttp

HERE = Path(__file__).parent
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
SECONDS, RATE = 12, 30
GREEN = (("#c7ffe6", "#33f29e", "#058f8f"), ("#f0ffb3", "#8cfa6b", "#0ab36b"), ("#ffffff", "#e6fff2", "#ffffff"))
DARK = GREEN[:2] + (("#054d38", "#0a6b4e", "#054d38"),)
GROUND = '<radialGradient id="ground" cx=".3" cy=".15" r="1.15"><stop offset="0" stop-color="#0d3a2d"/><stop offset=".55" stop-color="#04130f"/><stop offset="1" stop-color="#010504"/></radialGradient>'


def threads(size=1000, wide=1.0, colours=GREEN, depth=0.144):
    """The ring standing still, as lines."""
    found, radius = "", size * 0.28
    for number, (phase, width) in enumerate(((0, 0.187), (1.9, 0.15), (3.9, 0.079))):
        points = []
        for i in range(180):
            at = i / 90 * math.pi
            far = radius * (1 + depth * math.sin(3 * at + phase) * (0.6 + 0.4 * math.cos(at - phase)))
            points.append(f"{size / 2 + far * math.cos(at):.1f} {size / 2 + far * math.sin(at):.1f}")
        paint = colours if isinstance(colours, str) else f"url(#t{number})"
        found += f'<path d="M{"L".join(points)}Z" fill="none" stroke="{paint}" stroke-width="{radius * width * wide:.1f}" stroke-linejoin="round"/>'
    if isinstance(colours, str):
        return found
    shades = "".join(
        f'<linearGradient id="t{n}" gradientUnits="userSpaceOnUse" x1="{size * 0.2}" y1="{size * 0.2}" x2="{size * 0.8}" y2="{size * 0.8}">'
        + "".join(f'<stop offset="{i / 2}" stop-color="{shade}"/>' for i, shade in enumerate(trio)) + "</linearGradient>"
        for n, trio in enumerate(colours)
    )
    return f"<defs>{shades}</defs>{found}"


def svg(inside, size=1000):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}"><title>Cauta</title>{inside}</svg>\n'


PAGE = """<!doctype html><body style="margin:0"><script src="cauta-ring.js"></script><cauta-ring keep still style="width: 64px"></cauta-ring><script>
const ring = document.querySelector("cauta-ring");
function picture(size, now, light, ground, round) {   // ground: a colour, "icon" or nothing
  ring.toggleAttribute("light", light); Object.assign(ring.now, now); ring.draw(size);
  if (!ground) return ring.canvas.toDataURL("image/png");
  const sheet = document.createElement("canvas"); sheet.width = sheet.height = size;
  const pen = sheet.getContext("2d");
  if (round) { pen.beginPath(); pen.roundRect(0, 0, size, size, size * .225); pen.clip(); }
  if (ground === "icon") { const g = pen.createRadialGradient(size * .3, size * .15, 0, size * .3, size * .15, size * 1.15); g.addColorStop(0, "#0d3a2d"); g.addColorStop(.55, "#04130f"); g.addColorStop(1, "#010504"); pen.fillStyle = g; } else pen.fillStyle = ground;
  pen.fillRect(0, 0, size, size); pen.drawImage(ring.canvas, 0, 0); return sheet.toDataURL("image/png");
}
function drawing(words, wide, high) { return new Promise((yes, no) => { const image = new Image(); image.onerror = no; image.onload = () => { const sheet = document.createElement("canvas"); sheet.width = wide; sheet.height = high; sheet.getContext("2d").drawImage(image, 0, 0, wide, high); yes(sheet.toDataURL("image/png")); }; image.src = "data:image/svg+xml;base64," + btoa(words); }); }
</script>"""


async def main(folder: Path, icon: bool, still: bool) -> None:
    for part in ("pictures", "movies", "originals", "glasses"):
        (folder / part).mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp())
    shutil.copy(HERE / "cauta-ring.js", work)
    (work / "page.html").write_text(PAGE)
    chrome = subprocess.Popen([CHROME, "--headless=new", "--mute-audio", "--remote-debugging-port=0", f"--user-data-dir={work / 'chrome'}", "--no-first-run", (work / "page.html").as_uri()], stdout=-3, stderr=-3)
    try:
        port = work / "chrome/DevToolsActivePort"
        while not port.exists() or not port.read_text().strip():
            await asyncio.sleep(0.1)
        async with aiohttp.ClientSession() as web:
            base = f"http://127.0.0.1:{port.read_text().split()[0]}/json"
            while not (tabs := [tab for tab in await (await web.get(base)).json() if tab["type"] == "page"]):
                await asyncio.sleep(0.1)
            async with web.ws_connect(tabs[0]["webSocketDebuggerUrl"], max_msg_size=0) as line:
                number = 0

                async def draw(code: str) -> bytes:
                    nonlocal number
                    number += 1
                    await line.send_json({"id": number, "method": "Runtime.evaluate", "params": {"expression": code, "awaitPromise": True, "returnByValue": True}})
                    async for message in line:
                        answer = json.loads(message.data)
                        if answer.get("id") == number:
                            if "exceptionDetails" in answer["result"]:
                                raise SystemExit(json.dumps(answer["result"])[:600])
                            return base64.b64decode(answer["result"]["result"]["value"].split(",")[1])
                    raise SystemExit("Chrome closed")

                await asyncio.sleep(0.5)
                await pictures(draw, folder, icon)
                if not still:
                    await movies(draw, folder, work)
    finally:
        chrome.terminate()
        chrome.wait(10)
        shutil.rmtree(work, ignore_errors=True)
    for name in ("cauta-ring.js", "cauta-name.svg", "make.py", "README.md"):
        shutil.copy(HERE / name, folder / "originals" / name)
    shutil.copy(HERE.parent / "phone/Cauta/Ring.swift", folder / "originals/Ring.swift")
    shutil.copy(HERE / "ring.html", folder / "Cauta ring.html")
    shutil.copy(HERE / "cauta-ring.js", folder / "cauta-ring.js")
    shutil.copy(HERE / "README.md", folder / "README.md")


async def pictures(draw, folder: Path, icon: bool) -> None:
    still = json.dumps({"time": 0.9, "angle": 0.1, "depth": 0.09, "loud": 0.05, "wave": 0})
    put = lambda name, data: (folder / name).write_bytes(data)
    put("pictures/ring-2048.png", await draw(f"picture(2048, {still}, false)"))
    put("pictures/ring-512.png", await draw(f"picture(512, {still}, false)"))
    put("pictures/ring-for-light-2048.png", await draw(f"picture(2048, {still}, true)"))
    put("pictures/icon-square-1024.png", await draw(f"picture(1024, {still}, false, 'icon')"))
    put("pictures/icon-round-1024.png", await draw(f"picture(1024, {still}, false, 'icon', true)"))
    if icon:
        target = HERE.parent / "phone/Cauta/Assets.xcassets/AppIcon.appiconset/AppIcon.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", folder / "pictures/icon-square-1024.png", "-pix_fmt", "rgb24", target], check=True)  # Apple wants no transparency
    (folder / "originals/cauta-mark.svg").write_text(svg(threads()))
    (folder / "originals/cauta-mark-for-light.svg").write_text(svg(threads(colours=DARK)))
    (folder / "originals/cauta-mark-one-colour.svg").write_text(svg(threads(colours="currentColor")))
    (folder / "originals/cauta-icon.svg").write_text(svg(f'<defs>{GROUND}</defs><rect width="1000" height="1000" rx="225" fill="url(#ground)"/>' + threads()))
    name = (HERE / "cauta-name.svg").read_text()
    for kind, colour in (("white", "#ffffff"), ("green", "#3cfa78"), ("dark", "#054d38")):
        put(f"pictures/name-{kind}.png", await draw(f"drawing({json.dumps(name.replace('currentColor', colour).replace('<svg ', '<svg width=\"2332\" height=\"600\" '))}, 2332, 600)"))
    # For the G2: one green in 16 steps, so white on black. Small rings need thicker threads.
    grey = (("#5a5a5a",) * 3, ("#9a9a9a",) * 3, ("#ffffff",) * 3)
    for size, wide in ((144, 0.9), (100, 1.0), (64, 1.25)):
        words = svg(f'<rect width="1000" height="1000"/><g transform="translate(500 500) scale(1.36) translate(-500 -500)">{threads(wide=wide, colours=grey, depth=0.24)}</g>').replace("<svg ", f'<svg width="{size}" height="{size}" ')
        put(f"glasses/ring-{size}.png", await draw(f"drawing({json.dumps(words)}, {size}, {size})"))
    words = '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="52" viewBox="-30 -186 1188 309"><rect x="-30" y="-186" width="1188" height="309"/>' + name[name.index("<path") :].replace("<path", '<path fill="none" stroke="#fff" stroke-width="34" stroke-linecap="round" stroke-linejoin="round"')
    put("glasses/name-200.png", await draw(f"drawing({json.dumps(words)}, 200, 52)"))
    store_icon(folder / "glasses/store-icon-24.png")


def store_icon(path: Path) -> None:
    """Even's shop wants 24 by 24 points, drawn in blocks of two, in one light grey or nothing."""
    import struct
    import zlib

    rows = ("....####....", "..##....##..", ".#........#.", ".#.......#.#", "#.........##", "#..........#", "#..........#", "##.........#", "#.#.......#.", ".#........#.", "..##....##..", "....####....")
    data = b""
    for row in rows:
        data += (b"\0" + b"".join((b"\xf4\xf4\xf4\xff" if sign == "#" else b"\0\0\0\0") * 2 for sign in row)) * 2
    part = lambda kind, body: struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", 24, 24, 8, 6, 0, 0, 0)) + part(b"IDAT", zlib.compress(data)) + part(b"IEND", b""))


async def movies(draw, folder: Path, work: Path) -> None:
    """It swings there and back, so the end meets the beginning without a jump."""
    size = 1080
    for i in range(SECONDS * RATE):
        round_ = 2 * math.pi * i / (SECONDS * RATE)
        now = {"time": 1 + 3.2 * math.sin(round_), "angle": 0.3 * math.sin(round_ + 0.8), "depth": 0.1 + 0.025 * math.sin(2 * round_), "loud": 0.1 + 0.1 * math.sin(2 * round_ + 1), "wave": 0}
        (work / f"{i:04}.png").write_bytes(await draw(f"picture({size}, {json.dumps(now)}, false)"))
    source = ["ffmpeg", "-v", "error", "-y", "-framerate", str(RATE), "-i", str(work / "%04d.png")]
    black = "color=0x010504:s=1080x1080:r=30[b];[b][0]overlay=shortest=1:format=auto"
    out = folder / "movies"
    for job in (
        [*source, "-filter_complex", f"{black},format=yuv420p", "-c:v", "libx264", "-crf", "16", "-movflags", "+faststart", out / "ring-on-black.mp4"],
        [*source, "-c:v", "hevc_videotoolbox", "-alpha_quality", "0.9", "-q:v", "70", "-tag:v", "hvc1", "-pix_fmt", "bgra", out / "ring-transparent-apple.mov"],
        [*source, "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-crf", "24", "-b:v", "0", "-cpu-used", "4", "-row-mt", "1", out / "ring-transparent-web.webm"],
        [*source, "-filter_complex", f"{black},fps=20,scale=420:-1:flags=lanczos,split[a][c];[a]palettegen=max_colors=200[p];[c][p]paletteuse=dither=sierra2_4a", "-loop", "0", out / "ring.gif"],
    ):
        subprocess.run([str(word) for word in job], check=True)


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1]).expanduser(), *(word in sys.argv[2:] for word in ("icon", "still"))))
