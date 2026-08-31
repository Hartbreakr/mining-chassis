"""Provider protocol: anything with a name and generate(prompt) -> str."""
from typing import Protocol, runtime_checkable


@runtime_checkable
class Provider(Protocol):
    name: str

    def generate(self, prompt: str) -> str: ...
