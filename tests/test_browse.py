import pytest

from app.db import (init_db, add_note, list_notes, update_note, delete_note,
                    add_deck, rename_deck, delete_deck, deck_names)


@pytest.fixture
def conn(tmp_path):
    c = init_db(tmp_path / "t.db")
    return c


def test_list_notes_with_srs_state(conn):
    nid = add_note(conn, "Default", "Basic", {"Front": "猫", "Back": "cat"})
    notes = list_notes(conn)
    assert len(notes) == 1
    assert notes[0]["id"] == nid
    assert notes[0]["fields"]["Front"] == "猫"
    assert "due" in notes[0] and "interval_days" in notes[0]


def test_list_notes_filters_by_deck_and_text(conn):
    add_note(conn, "Default", "Basic", {"Front": "猫", "Back": "cat"})
    add_note(conn, "SelfMined", "Self Mine", {"Expression": "犬", "Meaning": "dog"})
    assert len(list_notes(conn, deck="SelfMined")) == 1
    assert len(list_notes(conn, q="犬")) == 1
    assert len(list_notes(conn, deck="SelfMined", q="猫")) == 0


def test_update_note_fields_and_deck(conn):
    nid = add_note(conn, "Default", "Basic", {"Front": "猫", "Back": "cat"})
    assert update_note(conn, nid, fields={"Front": "犬", "Back": "dog"}, deck="Vocab")
    n = list_notes(conn)[0]
    assert n["fields"]["Front"] == "犬"
    assert n["deck"] == "Vocab"
    assert "Vocab" in deck_names(conn)


def test_update_note_missing_returns_false(conn):
    assert update_note(conn, 999999, fields={"Front": "x"}) is False


def test_delete_note(conn):
    nid = add_note(conn, "Default", "Basic", {"Front": "猫", "Back": "cat"})
    assert delete_note(conn, nid) is True
    assert list_notes(conn) == []
    assert delete_note(conn, nid) is False


def test_deck_crud(conn):
    assert add_deck(conn, "  Vocab  ") is True
    assert "Vocab" in deck_names(conn)
    assert add_deck(conn, "   ") is False

    add_note(conn, "Vocab", "Basic", {"Front": "a", "Back": "b"})
    assert rename_deck(conn, "Vocab", "Words") is True
    assert "Words" in deck_names(conn) and "Vocab" not in deck_names(conn)
    assert list_notes(conn, deck="Words")[0]["fields"]["Front"] == "a"

    assert delete_deck(conn, "Words") is True
    assert "Words" not in deck_names(conn)
    assert list_notes(conn, deck="Default")[0]["fields"]["Front"] == "a"  # moved, not lost


def test_cannot_delete_default(conn):
    assert delete_deck(conn, "Default") is False
