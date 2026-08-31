"""Pluggable TTS: synthesize audio for any Japanese text.

Same philosophy as the LLM registry — reuse existing tools as plugins,
never hard-bind to one vendor. Config lives in providers.yaml:

    tts_active: edge
    tts_providers:
      edge:                       # default: edge-tts (free MS neural voices)
        type: command
        cmd: ["edge-tts", "--voice", "ja-JP-NanamiNeural",
              "--text", "{text}", "--write-media", "{out}"]
      piper:                      # or any other CLI: piper, say, openai...
        type: command
        cmd: ["piper", "--model", "ja_JP-x-low", "--output_file", "{out}"]

A provider is any command with {text} and {out} placeholders. Exit 0 and a
non-empty file at {out} = success.
"""
import hashlib
import re
import subprocess


class CommandTTSProvider:
    def __init__(self, name: str, cmd: list, timeout: int = 60, runner=None, **_):
        self.name = name
        self.cmd = _resolve_cmd(list(cmd))
        self.timeout = timeout
        self._runner = runner or self._run

    def _run(self, argv: list[str]):
        import os
        env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
        proc = subprocess.run(argv, capture_output=True, text=True,
                              timeout=self.timeout, encoding="utf-8",
                              errors="replace", env=env)
        if proc.returncode != 0:
            raise RuntimeError(f"{self.name}: exit {proc.returncode}: {proc.stderr[:300]}")

    def synthesize(self, text: str, out_path) -> None:
        argv = [part.replace("{text}", text).replace("{out}", str(out_path))
                for part in self.cmd]
        self._runner(argv)


DEFAULT_TTS = {
    "edge": {
        "type": "command",
        # sys.executable -m edge_tts: works out of the box because edge-tts
        # is an install dependency — no PATH setup needed by the end user.
        "cmd": [None, "-m", "edge_tts", "--voice", "ja-JP-NanamiNeural",
                "--text", "{text}", "--write-media", "{out}"],
    },
}


def _resolve_cmd(cmd: list) -> list:
    import sys
    return [sys.executable if part is None else part for part in cmd]


class TTSRegistry:
    """Reads tts_providers / tts_active from the same providers.yaml."""

    def __init__(self, cfg: dict | None):
        cfg = cfg or {}
        specs = cfg.get("tts_providers") or DEFAULT_TTS
        self._providers = {}
        for name, spec in specs.items():
            spec = dict(spec or {})
            spec.pop("type", None)  # only 'command' exists today
            try:
                self._providers[name] = CommandTTSProvider(name=name, **spec)
            except Exception:
                pass
        self.active_name = cfg.get("tts_active") or next(iter(self._providers), "")

    def names(self):
        return list(self._providers)

    def get(self, name: str | None = None):
        name = name or self.active_name
        if name not in self._providers:
            raise KeyError(f"no such tts provider: {name!r} (have: {self.names()})")
        return self._providers[name]


def speak_to_media(registry: TTSRegistry, text: str, media_dir,
                   provider: str | None = None) -> str:
    """Synthesize text into media_dir. Returns filename or '' on failure."""
    text = (text or "").strip()
    if not text:
        return ""
    digest = hashlib.sha1(text.encode()).hexdigest()[:12]
    safe = re.sub(r"[^\w]+", "_", text)[:24]
    fname = f"tts_{safe}_{digest}.mp3"
    out = media_dir / fname
    if out.exists():
        return fname  # cached
    try:
        registry.get(provider).synthesize(text, out)
        if out.exists() and out.stat().st_size > 0:
            return fname
        out.unlink(missing_ok=True)
    except Exception:
        out.unlink(missing_ok=True)
    return ""
