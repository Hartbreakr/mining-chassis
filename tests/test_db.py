import pytest

from app.db import init_db, add_note, find_notes, deck_names, get_pref, set_pref


@pytest.fixture
def conn(tmp_path):
    return init_db(tmp_path / "test.db")


def test_add_and_find_note(conn):
    nid = add_note(conn, deck="Default", model="Basic",
                   fields={"Front": "f", "Back": "b"}, tags=["yomichan"])
    notes = find_notes(conn, "deck:Default")
    assert len(notes) == 1
    assert notes[0]["id"] == nid
    assert notes[0]["fields"]["Front"] == "f"
    assert notes[0]["tags"] == ["yomichan"]


def test_find_by_tag_and_content(conn):
    add_note(conn, "Default", "Basic", {"Front": "ねこ", "Back": "cat"}, ["animal"])
    add_note(conn, "Default", "Basic", {"Front": "いぬ", "Back": "dog"}, [])
    assert len(find_notes(conn, "tag:animal")) == 1
    assert len(find_notes(conn, "ねこ")) == 1
    assert len(find_notes(conn, "")) == 2


def test_new_deck_autocreated(conn):
    add_note(conn, "Mining", "Basic", {"Front": "x", "Back": "y"})
    assert "Mining" in deck_names(conn)


def test_prefs_roundtrip(conn):
    assert get_pref(conn, "theme", "system") == "system"
    set_pref(conn, "theme", "dark")
    assert get_pref(conn, "theme") == "dark"
