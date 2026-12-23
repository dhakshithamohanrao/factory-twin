"""Records the 90-second video of the Machine 3 scenario, with captions and without sound.

Needs a running `factory-twin live --speed 3` with a model, and Chrome or Edge. The browser also
encodes the video, so no other program is needed.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import io
import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import websockets
from PIL import Image
from record_agent import PORT, Page, click, fetch

VIEW = (1200, 1010)
Scene = dict[str, Any]
PLAYER = """
window.play = async (scenes) => {
  const canvas = document.createElement('canvas');
  canvas.width = 1920; canvas.height = 1080;
  const c = canvas.getContext('2d');
  const kinds = ['video/mp4;codecs=avc1.640028', 'video/mp4', 'video/webm;codecs=vp9'];
  const mimeType = kinds.find(k => MediaRecorder.isTypeSupported(k));
  const recorder = new MediaRecorder(canvas.captureStream(30),
                                     {mimeType, videoBitsPerSecond: 6000000});
  const parts = [];
  recorder.ondataavailable = e => parts.push(e.data);
  const wrap = (text, x, y, width, line) => {
    for (const paragraph of text.split('\\n')) {
      let row = '';
      for (const word of paragraph.split(' ')) {
        if (c.measureText(row + word).width > width) { c.fillText(row, x, y); y += line; row = ''; }
        row += word + ' ';
      }
      c.fillText(row, x, y); y += line;
    }
    return y;
  };
  const load = async (src) => { const i = new Image(); i.src = src; await i.decode(); return i; };
  const draw = (scene, picture) => {
    c.fillStyle = '#f5f5f3'; c.fillRect(0, 0, 1920, 1080);
    const scale = Math.min(1240 / picture.width, 1010 / picture.height);
    const w = picture.width * scale, h = picture.height * scale;
    c.drawImage(picture, 1885 - w, (1080 - h) / 2, w, h);
    c.fillStyle = '#191919'; c.font = '600 46px Segoe UI, sans-serif';
    const y = wrap(scene.title, 50, 330, 520, 58);
    c.fillStyle = '#555555'; c.font = '30px Segoe UI, sans-serif';
    wrap(scene.text, 50, y + 20, 520, 44);
    c.font = '22px Segoe UI, sans-serif';
    c.fillText('Factory digital twin, Dhakshitha Mohan Rao', 50, 1035);
  };
  draw(scenes[0], await load(scenes[0].pictures[0]));
  recorder.start(1000);
  const begin = performance.now();
  let end = 0;
  for (const scene of scenes) {
    const start = end; end += scene.seconds * 1000;
    let shown = -1, picture;
    while (performance.now() - begin < end) {
      const part = (performance.now() - begin - start) / (scene.seconds * 1000);
      const last = scene.pictures.length - 1;
      const n = Math.max(0, Math.min(last, Math.floor(part * scene.pictures.length)));
      if (n !== shown) { picture = await load(scene.pictures[n]); shown = n; }
      draw(scene, picture);  // also when nothing moves, or the recorder drops the scene
      await new Promise(r => setTimeout(r, 30));
    }
  }
  await new Promise(r => { recorder.onstop = r; recorder.stop(); });
  const bytes = new Uint8Array(await new Blob(parts).arrayBuffer());
  let text = '';
  for (let i = 0; i < bytes.length; i += 32768) {
    text += String.fromCharCode(...bytes.subarray(i, i + 32768));
  }
  window.video = btoa(text); window.kind = mimeType;
};
"""


def as_url(picture: Image.Image) -> str:
    data = io.BytesIO()
    picture.save(data, "JPEG", quality=92)
    return "data:image/jpeg;base64," + base64.b64encode(data.getvalue()).decode()


async def film(page: Page, seconds: float, every: float = 0.5) -> list[Image.Image]:
    pictures = []
    for _ in range(max(1, round(seconds / every))):
        pictures.append(await page.picture())
        await asyncio.sleep(every)
    return pictures


async def follow_shift(
    page: Page, url: str, end: float, stop_at_decision: bool
) -> list[Image.Image]:
    """One picture every second and a half, until the time or the next decision."""
    pictures = [await page.picture()]
    while (state := fetch(f"{url}/api/state"))["now"] < end:
        open_decision = (state["proposal"] or {}).get("status") == "open"
        if open_decision and stop_at_decision:
            break
        if open_decision:
            await page.run("document.querySelector('tr.best .primary')?.click()")
        pictures.append(await page.picture())
        await asyncio.sleep(1.5)
    print(f"followed until minute {state['now']:.0f}", flush=True)
    return pictures


async def scenes(page: Page, url: str, request: str) -> list[Scene]:
    await page.call(
        "Emulation.setDeviceMetricsOverride",
        width=VIEW[0], height=VIEW[1], deviceScaleFactor=1, mobile=False,
    )  # fmt: skip
    await page.call("Page.navigate", url=url)
    await page.until("!!document.querySelector('.time')")
    result: list[Scene] = []

    def add(title: str, text: str, seconds: float, pictures: list[Image.Image]) -> None:
        print(f"{title} {len(pictures)} pictures", flush=True)
        result.append({"title": title, "text": text, "seconds": seconds, "pictures": pictures})

    while fetch(f"{url}/api/state")["now"] < 95:
        await asyncio.sleep(0.3)
    add(
        "Wait for the repair, or replan?",
        "A simulated factory with six machines. This digital twin follows it live.",
        8, await film(page, 6),
    )  # fmt: skip
    while fetch(f"{url}/api/state")["now"] < 120:
        await asyncio.sleep(0.2)
    await page.run("document.querySelector('[aria-label=\"Break machine M3\"]').click()")
    await page.until("document.querySelector('.machine.down') !== null")
    broken = await film(page, 2)
    late = await page.run("document.querySelector('header .bad')?.textContent ?? ''")
    add(
        "10:00. Machine 3 fails.",
        "The technician expects four hours. If the factory just waits: "
        + late.replace(" late", " orders late")
        + ".",
        9, broken,
    )  # fmt: skip
    await page.until("document.body.innerText.includes('Usual delay')")
    await page.run("document.querySelector('.scroll').scrollIntoView({block: 'end'})")
    add(
        "The twin compares plans",
        "Each plan runs through 100 simulated futures with different repair times.",
        9, await film(page, 1),
    )  # fmt: skip
    await page.run("document.querySelector('#ask').focus({preventScroll: true})")
    typing = [await page.picture()]
    for letter in request:
        await page.call("Input.insertText", text=letter)
        typing.append(await page.picture())
    add(
        "Say what matters",
        "In English or German. The language model runs on the same computer.",
        10, typing + typing[-1:] * 12,
    )  # fmt: skip
    await page.run(click("Plan again"))
    await page.until("document.body.innerText.includes('You asked')")
    await page.run("document.querySelector('.answer').scrollIntoView({block: 'center'})")
    add(
        "The agent answers",
        "It shows how it understood the request, and how likely each order is on time.",
        13, await film(page, 1),
    )  # fmt: skip
    await page.run("document.querySelector('tr.best .primary').click()")
    await page.until("document.body.innerText.includes('Approved and sent to the factory: Opt')")
    await page.run("window.scrollTo(0, 0)")
    add(
        "A person approves",
        "Only then does the plan reach the factory. Work moves from Machine 3 to Machine 4.",
        8, await film(page, 2),
    )  # fmt: skip
    follow = await follow_shift(page, url, 470, stop_at_decision=True)
    add(
        "The shift goes on",
        "The twin follows every step. Blue orders are on time, red ones are late.",
        7, follow,
    )  # fmt: skip
    if (fetch(f"{url}/api/state")["proposal"] or {}).get("status") == "open":
        await page.until("document.querySelector('tr.best .primary') !== null")
        asked = await film(page, 1)
        await page.run("document.querySelector('tr.best .primary').click()")
        add(
            "The repair takes longer",
            "The twin notices it, compares plans again and asks for a new decision.",
            9, asked + await film(page, 1),
        )  # fmt: skip
        add(
            "And on to the end",
            "The new plan is running.",
            5, await follow_shift(page, url, 470, stop_at_decision=False),
        )  # fmt: skip
    chart = Image.open("docs/images/results.png").convert("RGB")
    add(
        "171 minutes become 41",
        "Median delay per order in 200 new shifts. The optimizer beats all four simple rules in "
        "196 of them.",
        12, [chart],
    )  # fmt: skip
    return result


def save(parts: list[Scene], folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for i, scene in enumerate(parts):
        names = [f"{i}-{n:03}.png" for n in range(len(scene["pictures"]))]
        for name, picture in zip(names, scene["pictures"], strict=True):
            picture.save(folder / name)
        scene["pictures"] = names
    (folder / "scenes.json").write_text(json.dumps(parts, indent=1), encoding="utf-8")


def load(folder: Path) -> list[Scene]:
    parts: list[Scene] = json.loads((folder / "scenes.json").read_text(encoding="utf-8"))
    for scene in parts:
        scene["pictures"] = [Image.open(folder / n).convert("RGB") for n in scene["pictures"]]
    return parts


async def record(url: str, request: str, out: Path, folder: Path, only_encode: bool) -> None:
    tabs = fetch(f"http://127.0.0.1:{PORT}/json")
    address = next(t for t in tabs if t["type"] == "page")["webSocketDebuggerUrl"]
    async with websockets.connect(address, max_size=None) as socket:
        page = Page(socket)
        if not only_encode:
            save(await scenes(page, url, request), folder)
        parts = load(folder)
        print("seconds:", sum(s["seconds"] for s in parts))
        await page.call("Page.navigate", url="about:blank")
        await asyncio.sleep(1)
        await page.run("window.scenes = []; " + PLAYER)
        for scene in parts:
            await page.run(f"scenes.push({json.dumps({**scene, 'pictures': []})}); 0")
            for picture in scene["pictures"]:
                await page.run(f"scenes.at(-1).pictures.push({json.dumps(as_url(picture))}); 0")
        await page.run("play(scenes).catch(e => { window.failed = String(e); }); 0")
        await page.until("window.video !== undefined || window.failed !== undefined", 200)
        if failed := await page.run("window.failed"):
            raise RuntimeError(failed)
        kind = await page.run("window.kind")
        out = out.with_suffix(".mp4" if "mp4" in kind else ".webm")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(base64.b64decode(await page.run("window.video")))
        print(f"{out}: {out.stat().st_size / 1e6:.1f} MB, {kind}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", required=True, help="path of Chrome or Edge")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--request", default="Müller must ship today, and don't use M2.")
    parser.add_argument("--out", type=Path, default=Path("runs/machine-3.mp4"))
    parser.add_argument("--pictures", type=Path, default=Path("runs/video"))
    parser.add_argument("--only-encode", action="store_true", help="use the saved pictures again")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        browser = subprocess.Popen(
            [args.browser, "--headless=new", f"--remote-debugging-port={PORT}",
             f"--user-data-dir={profile}", "--no-first-run", "--disable-gpu", "about:blank"]
        )  # fmt: skip
        try:
            for _ in range(50):
                try:
                    fetch(f"http://127.0.0.1:{PORT}/json")
                    break
                except OSError:
                    asyncio.run(asyncio.sleep(0.3))
            asyncio.run(record(args.url, args.request, args.out, args.pictures, args.only_encode))
        finally:
            browser.terminate()
            browser.wait(20)


if __name__ == "__main__":
    main()
