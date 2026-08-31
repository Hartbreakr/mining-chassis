import pytest

from app.plugins.explainer import llm
from app.plugins.explainer.providers.command import CommandProvider
from app.plugins.explainer.providers.hermes import HermesProvider
from app.plugins.explainer.registry import ProviderRegistry


class FakeProvider:
    name = "fake"

    def __init__(self):
        self.last_prompt = None

    def generate(self, prompt):
        self.last_prompt = prompt
        return "explanation here"


@pytest.fixture
def registry(tmp_path):
    reg = ProviderRegistry(tmp_path / "providers.yaml")
    fake = FakeProvider()
    reg.register(fake)
    reg.active_name = "fake"
    return reg


def test_explain_dispatches_and_grounds_prompt(registry):
    out = llm.explain(registry, "猫が好き",
                      dictionary_entry={"kanji": "猫", "gloss": "cat"})
    assert out["provider"] == "fake"
    assert out["explanation"] == "explanation here"
    prompt = registry.get("fake").last_prompt
    assert "猫が好き" in prompt
    assert "cat" in prompt          # dictionary grounding
    assert "N5" in prompt           # learner profile


def test_registry_yaml_roundtrip(tmp_path):
    reg = ProviderRegistry(tmp_path / "providers.yaml")
    # default file is created with local + hermes entries
    assert "local" in reg.names()
    assert "hermes" in reg.names()
    reg.set_active("hermes")
    reg2 = ProviderRegistry(tmp_path / "providers.yaml")
    assert reg2.active_name == "hermes"


def test_unknown_provider_raises(registry):
    with pytest.raises(KeyError):
        registry.get("nonexistent")


def test_command_provider_prompt_as_arg():
    calls = []
    p = CommandProvider(name="c", cmd=["echo"], runner=lambda argv: (calls.append(argv), "out")[1])
    assert p.generate("hello") == "out"
    assert calls[0] == ["echo", "hello"]


def test_command_provider_prompt_substitution():
    calls = []
    p = CommandProvider(name="c", cmd=["tool", "--q", "{prompt}"],
                        runner=lambda argv: (calls.append(argv), "ok")[1])
    p.generate("ねこ")
    assert calls[0] == ["tool", "--q", "ねこ"]


def test_hermes_provider_runs_one_shot_and_trims():
    def fake_runner(argv):
        assert argv[:3] == ["hermes", "chat", "-q"]
        assert "が" in argv[3]
        return "[startup noise]\nThe particle が marks the subject."
    p = HermesProvider(runner=fake_runner)
    out = p.generate("Explain が in 猫が好き")
    assert out == "The particle が marks the subject."


def test_hermes_provider_extracts_boxed_answer():
    raw = (
        "Query: You are a tutor...\n\nInitializing agent...\n"
        "\x1b[38;2;255;191;0m────────\x1b[0m\n"
        "\x1b[1m╭─ ⚕ Hermes ────╮\x1b[0m\n"
        "\x1b[38;2;255;248;220m│ が marks the subject of the sentence. │\x1b[0m\n"
        "\x1b[1m╰───────────────╯\x1b[0m\n"
        "\nResume this session with:\n  hermes --resume 123\nTitle: x\nDuration: 6s\n"
    )
    p = HermesProvider(runner=lambda argv: raw)
    out = p.generate("prompt")
    assert out == "が marks the subject of the sentence."
