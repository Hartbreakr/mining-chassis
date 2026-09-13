"""End-to-end app tests via TestClient (isolated data dir)."""
import os

import pytest


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    os.environ["CHASSIS_DATA_DIR"] = str(tmp_path_factory.mktemp("data"))
    # import after env var so config picks up the temp dir
    from fastapi.testclient import TestClient
    import importlib
    import app.config, app.main
    importlib.reload(app.config)
    importlib.reload(app.main)
    return TestClient(app.main.app)


def test_healthz(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert "providers" in body


def test_ankiconnect_roundtrip(client):
    r = client.post("/", json={"action": "version", "version": 6})
    assert r.json() == {"result": 6}   # error key omitted on success (AnkiConnect/Yomitan compat)
    r = client.post("/", json={"action": "addNote", "version": 6, "params": {"note": {
        "deckName": "Default", "modelName": "Basic",
        "fields": {"Front": "ねこ", "Back": "cat"}, "tags": ["yomichan"]}}})
    assert "error" not in r.json()


def test_pages_render(client):
    for path in ("/", "/review", "/settings"):
        r = client.get(path)
        assert r.status_code == 200, path
        assert "miningchassis" in r.text.replace("<span>", "")


def test_settings_save(client):
    r = client.post("/settings", data={"theme": "dark", "accent": "#aa5566",
                                       "density": "compact"}, follow_redirects=False)
    assert r.status_code == 303
    assert 'data-theme="dark"' in client.get("/settings").text


def test_review_flow(client):
    # the note added above is due now
    r = client.get("/review")
    assert "Show answer" in r.text
    import re
    nid = int(re.search(r'data-note-id="(\d+)"', r.text).group(1))
    r = client.post("/api/review", json={"note_id": nid, "grade": 1})
    assert r.json()["repetitions"] == 1
