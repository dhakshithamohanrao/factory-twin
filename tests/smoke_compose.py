"""Checks the running Docker setup from outside: break M3, wait for a proposal, approve it.

Run with `python tests/smoke_compose.py` after `docker compose up`.
"""

from __future__ import annotations

import json
import time
import urllib.request
from typing import Any

URL = "http://localhost:8000/api"


def call(path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(
        URL + path, data=data, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        result: dict[str, Any] = json.load(response)
        return result


def wait_for(what: str, check: Any, seconds: float = 60) -> dict[str, Any]:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        view = call("/state")
        if check(view):
            print("ok:", what)
            return view
        time.sleep(1)
    raise SystemExit(f"timed out: {what}")


wait_for("the factory runs", lambda v: v["now"] > 10 and v["in_sync"])
call("/machines/M3/break", {"estimate": 240})
begin = time.monotonic()
view = wait_for("a plan is recommended", lambda v: v["proposal"] is not None)
print(
    f"reaction time {time.monotonic() - begin:.0f} s, recommended {view['proposal']['recommended']}"
)
call(f"/proposals/{view['proposal']['id']}/approve", {})
wait_for(
    "the factory follows the approved plan",
    lambda v: v["plan"]["planner"] == view["proposal"]["recommended"] and v["plan"]["version"] == 1,
)
