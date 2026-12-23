"""Fill the demo stack with an invented life, once (scripts/demo.sh). Standard library only.

It talks to the demo's own address and nothing else, and does nothing when the demo
already holds a source.
"""

import http.cookiejar
import json
import os
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

BORN = 1990
WAIT_SECONDS = 120


def main(origin: str, story: str) -> None:
    jar = urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
    opener = urllib.request.build_opener(jar)
    csrf = ""

    def call(method: str, path: str, body: Any = None) -> Any:
        request = urllib.request.Request(
            f"{origin}/api/v1{path}",
            method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={"content-type": "application/json", "x-csrf-token": csrf, "origin": origin},
        )
        with opener.open(request) as response:
            text = response.read()
        return json.loads(text) if text else None

    csrf = call(
        "POST",
        "/auth/login",
        {
            "email": os.environ["ATLAS_SEED_USER_EMAIL"],
            "password": os.environ["ATLAS_SEED_USER_PASSWORD"],
        },
    )["csrf_token"]
    if call("GET", "/sources"):
        return
    # The story goes straight to the map, as test data does with review off.
    call("PUT", "/settings", {"review_modes": {"test_data": "off"}})
    call(
        "PUT",
        "/chapters",
        {"birth_year": BORN, "adolescence_from": 13, "adulthood_from": 18},
    )
    source = call(
        "POST",
        "/sources",
        {
            "kind": "test_data",
            "title": "An invented life",
            "occurred_at": "2026-03-01T10:00:00Z",
            "test_data": json.loads(Path(story).read_text()),
        },
    )
    source_id = source.get("id") or source["source"]["id"]
    for _ in range(WAIT_SECONDS):
        status = call("GET", f"/sources/{source_id}")["status"]
        if status in ("ready", "failed"):
            break
        time.sleep(1)
    print(f"  An invented life is on the map ({status}).")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
