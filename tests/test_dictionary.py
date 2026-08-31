import gzip

import pytest

from app.plugins.dictionary.loader import init_dict_db, load_jmdict, is_loaded
from app.plugins.dictionary.lookup import lookup

SAMPLE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<JMdict>
<entry>
<ent_seq>1467640</ent_seq>
<k_ele><keb>猫</keb></k_ele>
<r_ele><reb>ねこ</reb></r_ele>
<sense><gloss>cat</gloss></sense>
</entry>
<entry>
<ent_seq>1000001</ent_seq>
<r_ele><reb>いぬ</reb></r_ele>
<sense><gloss>dog</gloss><gloss>canine</gloss></sense>
</entry>
<entry>
<ent_seq>1245280</ent_seq>
<k_ele><keb>空</keb></k_ele>
<r_ele><reb>そら</reb></r_ele>
<sense><gloss>sky</gloss></sense>
</entry>
<entry>
<ent_seq>1245290</ent_seq>
<k_ele><keb>空</keb></k_ele>
<r_ele><reb>から</reb></r_ele>
<sense><gloss>emptiness</gloss></sense>
</entry>
</JMdict>
"""


@pytest.fixture
def dict_conn(tmp_path):
    conn = init_dict_db(tmp_path / "dict.db")
    gz = tmp_path / "sample.gz"
    with gzip.open(gz, "wb") as fh:
        fh.write(SAMPLE_XML.encode())
    load_jmdict(conn, gz)
    return conn


def test_loaded_flag(dict_conn):
    assert is_loaded(dict_conn)


def test_lookup_by_kanji_and_reading(dict_conn):
    hits = lookup(dict_conn, "猫")
    assert hits and "cat" in hits[0]["gloss"]
    hits = lookup(dict_conn, "ねこ")
    assert hits and "cat" in hits[0]["gloss"]


def test_lookup_longest_prefix_fallback(dict_conn):
    hits = lookup(dict_conn, "ねこが")  # trailing particle
    assert hits and hits[0]["matched"] == "ねこ"


def test_lookup_miss(dict_conn):
    assert lookup(dict_conn, "xyz") == []


def test_senses_distinct_readings(dict_conn):
    from app.plugins.dictionary.lookup import senses
    out = senses(dict_conn, "空")
    readings = [s["reading"] for s in out]
    assert "そら" in readings and "から" in readings
    assert len(readings) == len(set(readings))   # deduped


def test_senses_single_reading(dict_conn):
    from app.plugins.dictionary.lookup import senses
    out = senses(dict_conn, "猫")
    assert len(out) == 1 and out[0]["reading"] == "ねこ"


def test_generate_card_uses_pinned_sense(dict_conn, tmp_path):
    from app.plugins.selfmine.generator import generate_card

    class NoLLM:
        def get(self, name=None):
            raise RuntimeError("no llm")

    hits = [{"kanji": "空", "reading": "から", "gloss": "emptiness", "matched": "空"}]
    sense = {"kanji": "空", "reading": "そら", "gloss": "sky"}
    card = generate_card("空", hits, NoLLM(), tmp_path,
                         fetcher=lambda url, binary=False: '{"results": []}',
                         sense=sense)
    assert card["fields"]["Reading"] == "そら"   # pinned sense wins over hits[0]
    assert card["fields"]["Meaning"] == "sky"
