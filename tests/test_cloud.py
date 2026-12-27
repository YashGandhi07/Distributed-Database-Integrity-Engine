"""The PersonalCloud contract against a small stand-in server, so these tests need nothing outside this repository."""
import http.server
import json
import threading
import uuid
from datetime import UTC, datetime

import pytest

from integritycore import cloud


@pytest.fixture
def server():
    store, state = {}, {"damage": None, "requests": []}

    class Handler(http.server.BaseHTTPRequestHandler):
        def reply(self, status, body=b"{}"):
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            data = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if self.headers["Authorization"] != "Bearer good":
                return self.reply(401)
            if self.path == "/v1/verify/canaries":
                key = str(uuid.uuid4())
                store[key] = data
                return self.reply(201, json.dumps({"id": key, "created_at": "2026-12-26T00:00:00Z", "expired": []}).encode())
            state["requests"].append((self.path, data))
            self.reply(202, b'{"stored": 1}')

        def do_GET(self):
            _, _, _, _, key, place = self.path.split("/")
            data = store.get(key)
            if state["damage"] == (place, "missing") or data is None:
                return self.reply(404)
            if state["damage"] == (place, "wrong"):
                data = bytes([data[0] ^ 1]) + data[1:]
            self.reply(200, data)

        def log_message(self, *_):
            pass
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}", state
    s.shutdown()


def test_intact_storage_passes_and_old_data_is_checked_again(server, tmp_path):
    c = cloud.Cloud(server[0], "good")
    first = cloud.verify(c, tmp_path / "ledger.json", wait=1)
    second = cloud.verify(c, tmp_path / "ledger.json", wait=1)
    assert len(first["copies"]) == 9 and len(second["copies"]) == 18 and all(cloud.verdict(second).values())


@pytest.mark.parametrize("place", cloud.PLACES)
@pytest.mark.parametrize("damage", ["wrong", "missing"])
def test_each_kind_of_damage_is_reported_where_it_is(server, tmp_path, place, damage):
    server[1]["damage"] = (place, damage)
    result = cloud.verify(cloud.Cloud(server[0], "good"), tmp_path / "ledger.json", wait=1)
    assert {o["outcome"] for o in result["copies"] if o["place"] == place} == {damage}
    assert list(cloud.verdict(result).values()) == [p != place for p in cloud.PLACES]


def test_refusals_are_errors_not_verdicts(server, tmp_path):
    with pytest.raises(RuntimeError, match="401"):
        cloud.verify(cloud.Cloud(server[0], "bad"), tmp_path / "ledger.json")
    with pytest.raises(RuntimeError, match="https"):
        cloud.Cloud("http://example.org", "x")


def test_new_data_may_wait_for_the_next_backup_but_old_data_may_not(server, tmp_path):
    c, state = cloud.Cloud(server[0], "good"), server[1]
    state["damage"] = ("restored", "missing")
    created = "2026-12-26T00:00:00Z"                             # what the stand-in answers
    age = (datetime.now(UTC) - datetime.fromisoformat(created)).total_seconds() / 3600
    young = cloud.verify(c, tmp_path / "a.json", wait=0, backup_hours=age + 1)
    assert {o["outcome"] for o in young["copies"] if o["place"] == "restored"} == {"pending"} and all(cloud.verdict(young).values())
    assert not all(cloud.verdict(cloud.verify(c, tmp_path / "b.json", wait=0, backup_hours=age - 1)).values())
