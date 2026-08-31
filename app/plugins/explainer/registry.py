"""Provider registry: instantiate providers from providers.yaml.

providers.yaml shape:

    active: my-model
    providers:
      my-model:
        type: openai_compat   # openai_compat | ollama | command | hermes
        base_url: https://openrouter.ai/api/v1
        model: some/model
        api_key: sk-...
      local:
        type: ollama
        model: qwen2.5:3b
      hermes:
        type: hermes
"""
from pathlib import Path

import yaml

from .providers.command import CommandProvider
from .providers.hermes import HermesProvider
from .providers.ollama import OllamaProvider
from .providers.openai_compat import OpenAICompatProvider

TYPES = {
    "openai_compat": OpenAICompatProvider,
    "ollama": OllamaProvider,
    "command": CommandProvider,
    "hermes": HermesProvider,
}

DEFAULT_YAML = """\
# Mining-chassis LLM providers. Any model, local or remote.
active: local
providers:
  local:
    type: ollama
    model: qwen2.5:3b
  hermes:
    type: hermes
  # example remote:
  # openrouter:
  #   type: openai_compat
  #   base_url: https://openrouter.ai/api/v1
  #   model: qwen/qwen3-32b
  #   api_key: YOUR_KEY
"""


class ProviderRegistry:
    def __init__(self, yaml_path: Path):
        self.yaml_path = Path(yaml_path)
        self._providers: dict = {}
        self.active_name: str = ""
        self.reload()

    def reload(self):
        if not self.yaml_path.exists():
            self.yaml_path.parent.mkdir(parents=True, exist_ok=True)
            self.yaml_path.write_text(DEFAULT_YAML, encoding="utf-8")
        cfg = yaml.safe_load(self.yaml_path.read_text(encoding="utf-8")) or {}
        self._providers = {}
        for name, spec in (cfg.get("providers") or {}).items():
            spec = dict(spec or {})
            ptype = spec.pop("type", "openai_compat")
            cls = TYPES.get(ptype)
            if cls:
                try:
                    self._providers[name] = cls(name=name, **spec)
                except Exception:
                    pass
        self.active_name = cfg.get("active") or (next(iter(self._providers), ""))

    def register(self, provider):
        self._providers[provider.name] = provider

    def names(self) -> list[str]:
        return list(self._providers)

    def get(self, name: str | None = None):
        name = name or self.active_name
        if name not in self._providers:
            raise KeyError(f"no such provider: {name!r} (have: {self.names()})")
        return self._providers[name]

    def set_active(self, name: str):
        if name not in self._providers:
            raise KeyError(f"no such provider: {name!r}")
        self.active_name = name
        cfg = yaml.safe_load(self.yaml_path.read_text(encoding="utf-8")) or {}
        cfg["active"] = name
        self.yaml_path.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
