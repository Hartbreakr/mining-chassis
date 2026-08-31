"""Run any CLI command as a provider. The universal escape hatch.

The prompt is appended as the final argument (or substituted for {prompt}).
"""
import subprocess


class CommandProvider:
    def __init__(self, name: str, cmd: list | str, timeout: int = 120,
                 runner=None, **_):
        self.name = name
        self.cmd = cmd.split() if isinstance(cmd, str) else list(cmd)
        self.timeout = timeout
        self._runner = runner or self._run

    def _run(self, argv: list[str]) -> str:
        import os
        env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
        proc = subprocess.run(
            argv, capture_output=True, text=True, timeout=self.timeout,
            encoding="utf-8", errors="replace", env=env,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"{self.name}: exit {proc.returncode}: {proc.stderr[:500]}")
        return proc.stdout

    def build_argv(self, prompt: str) -> list[str]:
        if any("{prompt}" in part for part in self.cmd):
            return [part.replace("{prompt}", prompt) for part in self.cmd]
        return self.cmd + [prompt]

    def generate(self, prompt: str) -> str:
        return self._runner(self.build_argv(prompt)).strip()
