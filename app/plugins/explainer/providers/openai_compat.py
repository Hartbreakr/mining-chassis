"""OpenAI-compatible chat completions provider.

Works with OpenAI, OpenRouter, LM Studio, vLLM, llama.cpp server,
Ollama's /v1 endpoint, hermes proxy — anything speaking the same wire format.
"""
import json
import urllib.request


class OpenAICompatProvider:
    def __init__(self, name: str, base_url: str, model: str,
                 api_key: str = "", timeout: int = 60, **_):
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    def generate(self, prompt: str) -> str:
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps({
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.3,
            }).encode(),
            headers={
                "Content-Type": "application/json",
                **({"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}),
            },
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read())
        return data["choices"][0]["message"]["content"].strip()
