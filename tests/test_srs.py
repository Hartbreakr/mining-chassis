import pytest

from app.db import init_db, add_note
from app.plugins.srs.scheduler import AGAIN, GOOD, EASY, schedule, review, due_notes, stats
from app.plugins.srs.cardbuilder import build_card


def test_again_resets():
    ease, interval, reps = schedule(2.5, 10.0, 4, AGAIN)
    assert reps == 0
    assert interval < 1.0
    assert ease < 2.5


def test_good_progression_reaches_long_interval():
    ease, interval, reps = 2.5, 0.0, 0
    for _ in range(4):
        ease, interval, reps = schedule(ease, interval, reps, GOOD)
    assert reps == 4
    assert interval > 10  # 1 -> 6 -> ~15 -> ~36


def test_easy_graduates_at_4d():
    _, interval, _ = schedule(2.5, 0.0, 0, EASY)
    assert interval == 4.0   # Anki-style easy graduation, not same as Good


def test_easy_boosts_ease():
    ease, _, _ = schedule(2.5, 1.0, 1, EASY)
    assert ease > 2.5


def test_review_persists_and_dequeues(tmp_path):
    conn = init_db(tmp_path / "t.db")
    nid = add_note(conn, "Default", "Basic", {"Front": "x", "Back": "y"})
    assert due_notes(conn) == [nid]
    out = review(conn, nid, GOOD)
    assert out["repetitions"] == 1
    assert due_notes(conn) == []          # now scheduled in the future
    s = stats(conn)
    assert s["total"] == 1 and s["due"] == 0
    assert s["mined_today"] == 1
    assert s["next_due_hours"] is not None


def test_preview_intervals(tmp_path):
    from app.plugins.srs.scheduler import preview_intervals
    conn = init_db(tmp_path / "t.db")
    nid = add_note(conn, "Default", "Basic", {"Front": "x", "Back": "y"})
    p = preview_intervals(conn, nid)
    assert set(p) == {"again", "good", "easy"}
    assert p["again"].endswith("m")       # ~10 minutes
    assert p["good"] == "1d"
    assert p["easy"] == "4d"              # must differ from good on new cards


def test_build_card_highlights_target():
    card = build_card({
        "Sentence": "猫が好きです。", "Expression": "猫",
        "Reading": "ねこ", "Meaning": "cat", "Audio": "[sound:neko.mp3]",
    })
    assert '<b class="target">猫</b>' in card["front"]
    assert "好きです" in card["front"]
    assert "ねこ" in card["back"]
    assert "cat" in card["back"]
    assert 'data-audio="/media/neko.mp3"' in card["back"]   # compact audio button
    assert "audio-btn" in card["back"]


def test_build_card_minimal_fields():
    card = build_card({"Front": "ねこ", "Back": "cat"})
    assert "ねこ" in card["front"]
    assert "cat" in card["back"]
