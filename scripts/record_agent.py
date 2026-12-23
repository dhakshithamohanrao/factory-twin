"""Records the agent in the dashboard: Machine 3 fails, a person asks, the agent plans.

Needs a running `factory-twin live` with a model, and Chrome, Edge or Chromium.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import io
import json
import socket
import subprocess
import tempfile
import urllib.request
from pathlib import Path
from typing import Any

import websockets
from PIL import Image


def free_port() -> int:
    """A new port each time, because a browser that is still closing blocks its old one."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


PORT = free_port()


def fetch(url: str) -> Any:
    with urllib.request.urlopen(url, timeout=10) as answer:
        return json.load(answer)


class Page:
    def __init__(self, connection: Any) -> None:
        self.socket, self.count = connection, 0

    async def call(self, method: str, **params: Any) -> Any:
        self.count += 1
        await self.socket.send(json.dumps({"id": self.count, "method": method, "params": params}))
        while True:
            answer = json.loads(await self.socket.recv())
            if answer.get("id") == self.count:
                if "error" in answer:
                    raise RuntimeError(answer["error"])
                return answer["result"]

    async def run(self, script: str) -> Any:
        result = await self.call("Runtime.evaluate", expression=script, returnByValue=True)
        return result["result"].get("value")

    async def until(self, script: str, seconds: float = 90) -> None:
        for _ in range(int(seconds * 5)):
            if await self.run(script):
                return
            await asyncio.sleep(0.2)
        raise TimeoutError(script)

    async def picture(self) -> Image.Image:
        data = (await self.call("Page.captureScreenshot", format="png"))["data"]
        return Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")


def click(text: str) -> str:
    found = f"[...document.querySelectorAll('button')].find(b => b.textContent.trim() === '{text}')"
    return f"{found}?.click()"


async def record(url: str, request: str, start: float, size: tuple[int, int]) -> list[Any]:
    tabs = fetch(f"http://127.0.0.1:{PORT}/json")
    address = next(t for t in tabs if t["type"] == "page")["webSocketDebuggerUrl"]
    frames: list[tuple[Image.Image, int]] = []
    async with websockets.connect(address, max_size=None) as connection:
        page = Page(connection)
        await page.call(
            "Emulation.setDeviceMetricsOverride",
            width=size[0], height=size[1], deviceScaleFactor=1, mobile=False,
        )  # fmt: skip
        await page.call("Page.navigate", url=url)
        await page.until("!!document.querySelector('.time')")
        while fetch(f"{url}/api/state")["now"] < start:
            await asyncio.sleep(0.5)
        frames.append((await page.picture(), 1500))
        await page.run("document.querySelector('[aria-label=\"Break machine M3\"]').click()")
        await page.until("document.querySelector('.machine.down') !== null")
        await page.until("document.body.innerText.includes('Usual delay')")
        frames.append((await page.picture(), 2500))
        await page.run("document.querySelector('#ask').focus()")
        for i in range(0, len(request), 6):
            await page.call("Input.insertText", text=request[i : i + 6])
            frames.append((await page.picture(), 120))
        frames.append((await page.picture(), 1200))
        await page.run(click("Plan again"))
        await page.until("document.body.innerText.includes('Comparing plans')")
        frames.append((await page.picture(), 1800))
        await page.until("document.body.innerText.includes('You asked')")
        frames.append((await page.picture(), 7000))
        # The recommended plan, not just the first one in the table.
        await page.run("document.querySelector('tr.best .primary').click()")
        await page.until(
            "document.body.innerText.includes('Approved and sent to the factory: Optimizer')"
        )
        await asyncio.sleep(1.5)
        frames.append((await page.picture(), 4000))
    return frames


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", required=True, help="path of Chrome, Edge or Chromium")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--request", default="Müller must ship today, and don't use M2.")
    parser.add_argument("--start", type=float, default=120, help="factory minute of the failure")
    parser.add_argument("--size", type=int, nargs=2, default=(1200, 1180))
    parser.add_argument("--out", type=Path, default=Path("docs/gifs/agent.gif"))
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
            frames = asyncio.run(record(args.url, args.request, args.start, tuple(args.size)))
        finally:
            browser.terminate()
            browser.wait(20)
    pictures = [picture.quantize(128) for picture, _ in frames]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    pictures[0].save(
        args.out, save_all=True, append_images=pictures[1:],
        duration=[ms for _, ms in frames], loop=0, optimize=True,
    )  # fmt: skip
    print(f"{args.out}: {len(frames)} pictures, {args.out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
