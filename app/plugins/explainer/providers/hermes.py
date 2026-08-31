"""Hermes Agent provider — a command provider that runs `hermes chat -q`.

Personalized dig-deeper: Hermes carries the learner's memory (level,
learning style), so its explanations are tutor-shaped, not dictionary-shaped.
"""
from .command import CommandProvider


class HermesProvider(CommandProvider):
    def __init__(self, name: str = "hermes", cmd=None, timeout: int = 180, runner=None, **_):
        super().__init__(name=name, cmd=cmd or ["hermes", "chat", "-q"],
                         timeout=timeout, runner=runner)

    def generate(self, prompt: str) -> str:
        out = super().generate(prompt)
        # trim any startup/preamble lines before the actual answer
        lines = [ln for ln in out.splitlines()
                 if not ln.startswith(("[", "Loading", "Session"))]
        return "\n".join(lines).strip() or out
