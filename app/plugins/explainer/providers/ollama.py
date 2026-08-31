"""Ollama local provider — thin wrapper over its OpenAI-compatible endpoint."""
from .openai_compat import OpenAICompatProvider


class OllamaProvider(OpenAICompatProvider):
    def __init__(self, name: str, model: str = "qwen2.5:3b",
                 base_url: str = "http://localhost:11434/v1", **kw):
        super().__init__(name=name, base_url=base_url, model=model, **kw)
