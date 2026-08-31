import pytest

from app.plugins.tts.engine import (
    CommandTTSProvider, TTSRegistry, speak_to_media, DEFAULT_TTS,
)


def make_runner(tmp_path, content=b"mp3data"):
    calls = []
    def runner(argv):
        calls.append(argv)
        # find the {out} substitution — last arg containing tmp_path
        for a in argv:
            if str(tmp_path) in a:
                from pathlib import Path
                Path(a).write_bytes(content)
    return runner, calls


def test_command_provider_substitutes_placeholders(tmp_path):
    runner, calls = make_runner(tmp_path)
    p = CommandTTSProvider(name="t", cmd=["tts", "--text", "{text}", "--out", "{out}"],
                           runner=runner)
    p.synthesize("ねこ", tmp_path / "x.mp3")
    assert calls[0] == ["tts", "--text", "ねこ", "--out", str(tmp_path / "x.mp3")]


def test_registry_defaults():
    reg = TTSRegistry(None)
    assert "edge" in reg.names()
    assert reg.active_name == "edge"


def test_registry_custom_config():
    cfg = {"tts_active": "piper",
           "tts_providers": {"piper": {"type": "command", "cmd": ["piper", "{text}", "{out}"]}}}
    reg = TTSRegistry(cfg)
    assert reg.names() == ["piper"]
    assert reg.active_name == "piper"


def test_speak_to_media_success_and_cache(tmp_path):
    runner, calls = make_runner(tmp_path)
    reg = TTSRegistry({"tts_providers": {"t": {"cmd": ["x", "{text}", "{out}"]}}})
    reg._providers["t"]._runner = runner
    f1 = speak_to_media(reg, "猫が好き", tmp_path)
    assert f1.startswith("tts_") and f1.endswith(".mp3")
    assert (tmp_path / f1).read_bytes() == b"mp3data"
    f2 = speak_to_media(reg, "猫が好き", tmp_path)   # cached — no second call
    assert f2 == f1
    assert len(calls) == 1


def test_speak_to_media_failure_returns_empty(tmp_path):
    def bad_runner(argv):
        raise RuntimeError("no voice")
    reg = TTSRegistry({"tts_providers": {"t": {"cmd": ["x", "{text}", "{out}"]}}})
    reg._providers["t"]._runner = bad_runner
    assert speak_to_media(reg, "ねこ", tmp_path) == ""


def test_speak_to_media_empty_text(tmp_path):
    reg = TTSRegistry(None)
    assert speak_to_media(reg, "  ", tmp_path) == ""
