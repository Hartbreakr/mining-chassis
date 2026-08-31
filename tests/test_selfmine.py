import json

import pytest

from app.plugins.selfmine.generator import (
    _parse_llm_json, fetch_image, generate_card,
)


class FakeProvider:
    name = "fake"

    def __init__(self, reply):
        self.reply = reply

    def generate(self, prompt):
        self.last_prompt = prompt
        return self.reply


class FakeRegistry:
    def __init__(self, provider):
        self.provider = provider

    def get(self, name=None):
        return self.provider


LLM_REPLY = json.dumps({
    "sentence": "猫がいます。",
    "sentence_en": "There is a cat.",
    "explanation": "猫 is the everyday word for cat.",
    "image_query": "cat",
})


def test_parse_llm_json_tolerates_fences():
    raw = "```json\n" + LLM_REPLY + "\n```"
    out = _parse_llm_json(raw)
    assert out["sentence"] == "猫がいます。"


def test_parse_llm_json_garbage():
    assert _parse_llm_json("not json at all") == {}


def fake_fetcher_factory(tmp_path):
    def fetcher(url, binary=False):
        if "api.openverse.org" in url:
            return json.dumps({"results": [{"thumbnail": "http://img/x.jpg"}]})
        return b"\xff\xd8fakejpegdata"
    return fetcher


def test_fetch_image_saves_file(tmp_path):
    fname = fetch_image("cat", tmp_path, fetcher=fake_fetcher_factory(tmp_path))
    assert fname.startswith("selfmine_cat")
    assert (tmp_path / fname).exists()


def test_fetch_image_no_results(tmp_path):
    def fetcher(url, binary=False):
        return json.dumps({"results": []})
    assert fetch_image("xyz", tmp_path, fetcher=fetcher) == ""


def test_generate_card_full(tmp_path):
    reg = FakeRegistry(FakeProvider(LLM_REPLY))
    hits = [{"kanji": "猫", "reading": "ねこ", "gloss": "cat", "matched": "猫"}]
    card = generate_card("猫", hits, reg, tmp_path,
                         fetcher=fake_fetcher_factory(tmp_path))
    f = card["fields"]
    assert f["Expression"] == "猫"
    assert f["Reading"] == "ねこ"
    assert f["Meaning"] == "cat"
    assert f["Sentence"] == "猫がいます。"
    assert "everyday word" in f["Explanation"]
    assert card["image"] and "selfmine_cat" in f["Picture"]
    assert card["llm_used"]
    # prompt was grounded in the dictionary entry
    assert "cat" in reg.provider.last_prompt


def test_generate_card_llm_down_degrades(tmp_path):
    class Boom:
        name = "boom"
        def generate(self, prompt):
            raise RuntimeError("provider offline")
    reg = FakeRegistry(Boom())
    hits = [{"kanji": "猫", "reading": "ねこ", "gloss": "cat", "matched": "猫"}]
    card = generate_card("猫", hits, reg, tmp_path,
                         fetcher=fake_fetcher_factory(tmp_path))
    assert not card["llm_used"]
    assert "offline" in card["llm_error"]
    assert card["fields"]["Reading"] == "ねこ"   # dictionary part still works
    assert card["image"]                          # image from gloss fallback query
