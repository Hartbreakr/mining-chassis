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
