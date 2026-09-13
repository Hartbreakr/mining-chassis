import pytest

from app import ankiconnect
from app.db import init_db


@pytest.fixture
def conn(tmp_path):
    return init_db(tmp_path / "test.db")


def rpc(conn, action, params=None):
    return ankiconnect.handle(conn, {"action": action, "version": 6, "params": params or {}})


def test_version(conn):
    # Real AnkiConnect omits "error" on success (Yomitan throws if the key is
    # present at all, even {"error": null}). Assert the key is absent.
    assert rpc(conn, "version") == {"result": 6}


def test_deck_names(conn):
    out = rpc(conn, "deckNames")
    assert "error" not in out
    assert "Default" in out["result"]


def test_unknown_action(conn):
    out = rpc(conn, "explodeCollection")
    assert out["result"] is None
    assert "unsupported" in out["error"]


def test_add_note_and_find(conn):
    note = {"deckName": "Default", "modelName": "Basic",
            "fields": {"Front": "ねこ", "Back": "cat"}, "tags": ["yomichan"]}
    out = rpc(conn, "addNote", {"note": note})
    assert "error" not in out
    nid = out["result"]
    found = rpc(conn, "findNotes", {"query": "deck:Default"})
    assert nid in found["result"]
    info = rpc(conn, "notesInfo", {"notes": [nid]})
    assert info["result"][0]["fields"]["Front"]["value"] == "ねこ"


def test_duplicate_rejected(conn):
    note = {"deckName": "Default", "modelName": "Basic",
            "fields": {"Front": "ねこ", "Back": "cat"}}
    assert "error" not in rpc(conn, "addNote", {"note": dict(note)})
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
    assert "error" not in out
    assert out["result"][0]["result"] == 6
    assert "Default" in out["result"][1]["result"]


def test_store_media(conn, tmp_path, monkeypatch):
    import base64
    from app import ankiconnect as ac
    monkeypatch.setattr(ac, "MEDIA_DIR", tmp_path)
    out = rpc(conn, "storeMediaFile",
              {"filename": "x.mp3", "data": base64.b64encode(b"audio").decode()})
    assert "error" not in out
    assert (tmp_path / "x.mp3").read_bytes() == b"audio"
