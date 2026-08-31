import pytest

from app import ankiconnect
from app.db import init_db


@pytest.fixture
def conn(tmp_path):
    return init_db(tmp_path / "test.db")


def rpc(conn, action, params=None):
    return ankiconnect.handle(conn, {"action": action, "version": 6, "params": params or {}})


def test_version(conn):
    assert rpc(conn, "version") == {"result": 6, "error": None}


def test_deck_names(conn):
    out = rpc(conn, "deckNames")
    assert out["error"] is None
    assert "Default" in out["result"]


def test_unknown_action(conn):
    out = rpc(conn, "explodeCollection")
    assert out["result"] is None
    assert "unsupported" in out["error"]


def test_add_note_and_find(conn):
    note = {"deckName": "Default", "modelName": "Basic",
            "fields": {"Front": "ねこ", "Back": "cat"}, "tags": ["yomichan"]}
    out = rpc(conn, "addNote", {"note": note})
    assert out["error"] is None
    nid = out["result"]
    found = rpc(conn, "findNotes", {"query": "deck:Default"})
    assert nid in found["result"]
    info = rpc(conn, "notesInfo", {"notes": [nid]})
    assert info["result"][0]["fields"]["Front"]["value"] == "ねこ"


def test_duplicate_rejected(conn):
    note = {"deckName": "Default", "modelName": "Basic",
            "fields": {"Front": "ねこ", "Back": "cat"}}
    assert rpc(conn, "addNote", {"note": dict(note)})["error"] is None
    dup = rpc(conn, "addNote", {"note": dict(note)})
    assert dup["result"] is None
    assert "duplicate" in dup["error"]
    can = rpc(conn, "canAddNotes", {"notes": [dict(note)]})
    assert can["result"] == [False]


def test_multi(conn):
    out = rpc(conn, "multi", {"actions": [
        {"action": "version"},
        {"action": "deckNames"},
    ]})
    assert out["error"] is None
    assert out["result"][0]["result"] == 6
    assert "Default" in out["result"][1]["result"]


def test_store_media(conn, tmp_path, monkeypatch):
    import base64
    from app import ankiconnect as ac
    monkeypatch.setattr(ac, "MEDIA_DIR", tmp_path)
    out = rpc(conn, "storeMediaFile",
              {"filename": "x.mp3", "data": base64.b64encode(b"audio").decode()})
    assert out["error"] is None
    assert (tmp_path / "x.mp3").read_bytes() == b"audio"
