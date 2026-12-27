"""Independent verification of a PersonalCloud server over its public API (contract: PersonalCloud docs/API.md).

This program makes up the data, keeps its own copy, and later reads it back from the live database, from object storage
and from a restored backup. It compares bytes, so it relies on nothing the server says about itself. The two projects
share no code; either works without the other."""

from __future__ import annotations

import hashlib
import json
import os
import random
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

PLACES = ("database", "objects", "restored")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


class Cloud:
    def __init__(self, url: str, token: str) -> None:
        if not url.startswith(("https://", "http://127.0.0.1:")):
            raise RuntimeError("the cloud address must use https")
        self.url, self.token, self.opener = url.rstrip("/"), token, urllib.request.build_opener(_NoRedirect())

    def __call__(self, method: str, path: str, data: bytes | None = None, kind: str = "application/octet-stream") -> bytes | None:
        """None when the server says it isn't there."""
        request = urllib.request.Request(self.url + path, data, {"Authorization": f"Bearer {self.token}", "Content-Type": kind}, method=method)
        try:
            with self.opener.open(request, timeout=30) as reply:
                return reply.read()
        except urllib.error.HTTPError as e:
            with e:
                if e.code == 404:
                    return None
                raise RuntimeError(f"{method} {path}: HTTP {e.code}") from None


def payload(seed: int, size: int) -> bytes:
    return random.Random(seed).randbytes(size)


def verify(cloud: Cloud, ledger: Path, sizes: tuple[int, ...] = (1, 4096, 65536), wait: float = 60, backup_hours: float = 0) -> dict:
    """Checks everything written on earlier runs too: storage that decays slowly is only caught by old data.

    `backup_hours`: how old data may be without being in a restored backup yet. It is then reported as pending, not as missing."""
    known = json.loads(ledger.read_text()) if ledger.exists() else []
    fresh = []
    for size in sizes:
        seed = int.from_bytes(os.urandom(4))
        reply = json.loads(cloud("POST", "/v1/verify/canaries", payload(seed, size)))
        known = [k for k in known if k["id"] not in reply["expired"]] + [{"id": reply["id"], "seed": seed, "size": size, "created": reply["created_at"]}]
        fresh.append(reply["id"])
        ledger.parent.mkdir(parents=True, exist_ok=True)
        partial = ledger.with_suffix(".partial")
        partial.write_text(json.dumps(known, indent=1))
        partial.replace(ledger)
    cloud("POST", "/v1/verify/drill")
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline and any(cloud("GET", f"/v1/verify/canaries/{c}/restored") is None for c in fresh):
        time.sleep(1)
    outcomes = []
    for k in known:
        expected = payload(k["seed"], k["size"])
        for place in PLACES:
            got = cloud("GET", f"/v1/verify/canaries/{k['id']}/{place}")
            young = datetime.now(UTC) - datetime.fromisoformat(k["created"]) < timedelta(hours=backup_hours)
            outcomes.append({"id": k["id"], "place": place, "created": k["created"], "size": k["size"],
                             "outcome": ("pending" if place == "restored" and young else "missing") if got is None else "correct" if got == expected else "wrong",
                             "expected_sha256": hashlib.sha256(expected).hexdigest(), "got_sha256": None if got is None else hashlib.sha256(got).hexdigest()})
    return {"copies": outcomes}


def verdict(result: dict) -> dict[str, bool]:
    def all_correct(place: str) -> bool:
        return all(o["outcome"] in ("correct", "pending") for o in result["copies"] if o["place"] == place)
    return {"database returns what was written": all_correct("database"), "object storage returns what was written": all_correct("objects"),
            "a restored backup returns what was written": all_correct("restored")}


def publish(cloud: Cloud, run: dict) -> bool:
    """Sends a finished record to the portal. The local record stays the original; a failure here changes nothing."""
    body = {"scenario": run["experiment"], "build": run["label"], "verdict": "passed" if all(run["checks"].values()) else "violated", "record": run}
    return json.loads(cloud("POST", "/v1/ingest/integrity", json.dumps(body).encode(), "application/json"))["stored"] == 1
