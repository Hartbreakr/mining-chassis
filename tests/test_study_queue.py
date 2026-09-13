"""Study queue: category scoping, ordering modes, per-deck stats."""
import time

import pytest

from app.db import init_db, add_note, add_deck
from app.plugins.srs import scheduler as s


@pytest.fixture
def conn(tmp_path):
    c = init_db(tmp_path / "t.db")
    add_deck(c, "Kanji")
    add_deck(c, "Vocab")
    return c


def _seed(conn, deck, n, prefix):
    ids = []
    for i in range(n):
        ids.append(add_note(conn, deck=deck, model="Basic",
                            fields={"Front": f"{prefix}{i}", "Back": "x"}, tags=[]))
    return ids


def test_due_notes_scoped_to_deck(conn):
    k = _seed(conn, "Kanji", 5, "k")
    v = _seed(conn, "Vocab", 3, "v")
    assert set(s.due_notes(conn, deck="Kanji")) == set(k)
    assert set(s.due_notes(conn, deck="Vocab")) == set(v)
    assert set(s.due_notes(conn)) == set(k) | set(v)


def test_shuffle_changes_insertion_order_but_is_stable_within_day(conn):
    ids = _seed(conn, "Kanji", 40, "k")
    a = s.due_notes(conn, limit=100, mode="shuffle")
    b = s.due_notes(conn, limit=100, mode="shuffle")
    assert a == b                      # same day → same order (refresh-safe)
    assert set(a) == set(ids)
    assert a != ids                    # 40 cards: astronomically unlikely to stay sorted


def test_shuffle_order_differs_across_days(conn):
    _seed(conn, "Kanji", 30, "k")
    rows = s._due_rows(conn)
    t0 = time.time()
    day1 = s.order_queue(rows, "shuffle", None, now=t0)
    day2 = s.order_queue(rows, "shuffle", None, now=t0 + s.DAY)
    assert set(day1) == set(day2) and day1 != day2


def test_interleave_alternates_decks(conn):
    _seed(conn, "Kanji", 6, "k")
    _seed(conn, "Vocab", 6, "v")
    q = s.due_notes(conn, limit=100, mode="interleave")
    decks = [conn.execute("SELECT deck FROM notes WHERE id=?", (i,)).fetchone()[0] for i in q]
    # round-robin: no two consecutive cards from the same deck while both have cards
    assert all(decks[i] != decks[i + 1] for i in range(len(decks) - 1))


def test_oldest_mode_is_most_overdue_first(conn):
    ids = _seed(conn, "Kanji", 3, "k")
    now = time.time()
    # make ids[2] the most overdue, ids[0] the least
    for nid, back in zip(ids, (1, 2, 3)):
        conn.execute("UPDATE reviews SET due=? WHERE note_id=?", (now - back * 3600, nid))
    conn.commit()
    assert s.due_notes(conn, mode="oldest") == [ids[2], ids[1], ids[0]]


def test_unknown_mode_falls_back_to_default(conn):
    ids = _seed(conn, "Kanji", 5, "k")
    assert set(s.due_notes(conn, mode="bogus")) == set(ids)


def test_stats_per_deck_and_deck_stats(conn):
    _seed(conn, "Kanji", 4, "k")
    _seed(conn, "Vocab", 2, "v")
    assert s.stats(conn)["total"] == 6
    assert s.stats(conn, "Kanji")["total"] == 4
    assert s.stats(conn, "Kanji")["due"] == 4
    by = {d["deck"]: d for d in s.deck_stats(conn)}
    assert by["Kanji"]["due"] == 4 and by["Vocab"]["total"] == 2
    assert by["Default"]["total"] == 0          # empty decks still listed
