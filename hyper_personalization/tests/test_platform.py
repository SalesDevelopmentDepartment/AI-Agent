import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from hp.interfaces.web.engines.catalog import ENGINE_CATALOG, LAYERS, PHASES, STATUSES
from hp.interfaces.web.platform import Platform
from hp.interfaces.web.server import make_handler


class FakeEngine:
    engine_id = "promotion"

    def __init__(self):
        self.started = False

    def start(self):
        self.started = True

    def summary(self):
        return {"state": "ready", "message": "Siap"}

    def handle(self, method, route, query, body):
        if route == "echo":
            return {"method": method, "body": body, "q": query.get("x", [None])[0]}
        if route == "governance":
            return {"saved": True}
        if route == "boom":
            raise RuntimeError("belum siap")
        raise FileNotFoundError(route)


@pytest.fixture(scope="module")
def base():
    platform = Platform({"promotion": FakeEngine()})
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(platform))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def _get(url, data=None):
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_catalog_engines_are_unique_and_complete():
    ids = [e["id"] for e in ENGINE_CATALOG]
    assert len(ids) == len(set(ids)) and "promotion" in ids
    for e in ENGINE_CATALOG:
        assert {"name", "code", "question", "summary", "metric", "flow", "inputs", "outputs", "phase"} <= set(e)


def test_catalog_modules_reference_valid_layers_phases_and_dependencies():
    ids = {e["id"] for e in ENGINE_CATALOG}
    layers = {lay["id"] for lay in LAYERS}
    phases = {ph["no"] for ph in PHASES}
    statuses = {st["id"] for st in STATUSES}
    assert len({e["code"] for e in ENGINE_CATALOG}) == len(ENGINE_CATALOG)
    for e in ENGINE_CATALOG:
        assert e["layer"] in layers and e["phase_no"] in phases and e["status"] in statuses
        assert e["source"] and set(e["deps"]) <= ids and e["id"] not in e["deps"]
        if e["status"] == "deferred":
            assert e["trigger"]
        if e["status"] in ("built", "partial", "shadow"):
            assert e["built"]
    assert all(any(e["layer"] == lay for e in ENGINE_CATALOG) for lay in layers)


def test_platform_lists_all_engines_with_live_flag(base):
    code, body = _get(base + "/api/platform")
    data = json.loads(body)
    assert code == 200 and len(data["engines"]) == len(ENGINE_CATALOG) and len(data["layers"]) == len(LAYERS)
    live = {e["id"]: e["live"] for e in data["engines"]}
    assert live["promotion"] and not live["winback"]


def test_engine_routes_dispatch_and_errors(base):
    code, body = _get(base + "/api/engines/promotion/echo?x=1")
    assert code == 200 and json.loads(body) == {"method": "GET", "body": {}, "q": "1"}
    code, body = _get(base + "/api/engines/promotion/echo", {"a": 1})
    assert json.loads(body)["body"] == {"a": 1, "author": None}
    assert _get(base + "/api/engines/promotion/boom")[0] == 409
    assert _get(base + "/api/engines/promotion/nope")[0] == 404
    assert _get(base + "/api/engines/winback/status")[0] == 404


def test_static_and_spa_fallback(base):
    code, body = _get(base + "/engine/promotion")
    assert code == 200 and b"PEPITO Decision Intelligence" in body
    assert _get(base + "/static/js/main.js")[0] == 200
    assert _get(base + "/static/nope.js")[0] == 404


def test_static_path_traversal_blocked(base):
    import http.client
    host, port = base.replace("http://", "").split(":")
    for path in ("/static/../server.py", "/static/js/../../../platform.py", "/static/..%2F..%2Fserver.py"):
        c = http.client.HTTPConnection(host, int(port))
        c.request("GET", path)
        r = c.getresponse()
        body = r.read()
        assert r.status == 404 and b"import" not in body


def test_write_routes_are_limited_to_editors(monkeypatch):
    import hp.interfaces.web.server as server
    monkeypatch.setattr(server, "LOCAL", frozenset())
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(Platform({"promotion": FakeEngine()})))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        code, body = _get(url + "/api/platform")
        assert code == 200 and json.loads(body)["viewer"]["can_edit"] is False
        assert _get(url + "/api/engines/promotion/governance", {"overrides": {}})[0] == 403
        assert _get(url + "/api/engines/promotion/echo", {"a": 1})[0] == 200
    finally:
        httpd.shutdown()


def test_local_client_can_edit(base):
    code, body = _get(base + "/api/platform")
    assert json.loads(body)["viewer"]["can_edit"] is True
    assert _get(base + "/api/engines/promotion/governance", {"overrides": {}})[0] == 200


def test_team_member_ip_grants_edit_rights(monkeypatch, tmp_path):
    import hp.interfaces.web.server as server
    monkeypatch.setattr(server, "LOCAL", frozenset())
    team = tmp_path / "team.json"
    team.write_text(json.dumps({"members": [{"name": "B", "ip": "127.0.0.1"}]}), encoding="utf-8")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(Platform({"promotion": FakeEngine()}, team_path=team)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        data = json.loads(_get(url + "/api/platform")[1])
        assert data["viewer"]["can_edit"] is True and "ip" not in data["team"]["members"][0]
        assert _get(url + "/api/engines/promotion/governance", {"overrides": {}})[0] == 200
    finally:
        httpd.shutdown()


def test_docs_endpoints_return_program_and_module_markdown(base):
    code, body = _get(base + "/api/docs/program")
    data = json.loads(body)
    assert code == 200 and "## Roadmap" in data["markdown"] and "## Pembagian kerja" in data["markdown"]
    code, body = _get(base + "/api/docs/module/holdout")
    data = json.loads(body)
    assert code == 200 and data["title"].startswith("HLD") and "**Pertanyaan bisnis:**" in data["markdown"]
    assert _get(base + "/api/docs/module/tidak-ada")[0] == 404
