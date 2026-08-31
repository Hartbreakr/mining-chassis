"""Hermes Agent provider — a command provider that runs `hermes chat -q`.

Personalized dig-deeper: Hermes carries the learner's memory (level,
learning style), so its explanations are tutor-shaped, not dictionary-shaped.
"""
import re

from .command import CommandProvider

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
BOX_CHARS = "╭╮╰╯│─"


class HermesProvider(CommandProvider):
    def __init__(self, name: str = "hermes", cmd=None, timeout: int = 180, runner=None, **_):
        super().__init__(name=name, cmd=cmd or ["hermes", "chat", "-q"],
                         timeout=timeout, runner=runner)

    def generate(self, prompt: str) -> str:
        raw = self._runner(self.build_argv(prompt))
        return _extract_answer(raw)


def _extract_answer(raw: str) -> str:
    """Pull the assistant's reply out of hermes CLI output.

    Strategy: strip ANSI, take the content inside the response box if present,
    otherwise drop the echoed query/preamble and the session footer.
    """
    text = ANSI_RE.sub("", raw)

    # box format: content lives between the ╭─ ... ╮ and ╰ ... ╯ lines
    lines = text.splitlines()
    box_start = next((i for i, ln in enumerate(lines) if ln.lstrip().startswith("╭")), None)
    if box_start is not None:
        box_end = next((i for i in range(box_start + 1, len(lines))
                        if lines[i].lstrip().startswith("╰")), len(lines))
        content = [ln.strip().strip("│").strip()
                   for ln in lines[box_start + 1:box_end]]
        answer = "\n".join(ln for ln in content if ln and not set(ln) <= set(BOX_CHARS))
        if answer:
            return answer.strip()

    # fallback: cut echoed query and footer
    keep: list[str] = []
    skipping = text.lstrip().startswith("Query:")
    for ln in lines:
        s = ln.strip()
        if skipping:
            if not s:  # blank line ends the echoed query block eventually
                skipping = False
            continue
        if s.startswith(("Resume this session", "Title:", "Duration:", "Messages:",
                         "hermes --resume", "hermes -c", "Initializing", "[", "Loading", "Session")):
            continue
        if set(s) <= set(BOX_CHARS + "─ "):
            continue
        keep.append(ln)
    return "\n".join(keep).strip() or text.strip()
