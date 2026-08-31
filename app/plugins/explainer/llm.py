"""Dig-deeper explainer: builds an N5-friendly prompt grounded in JMdict data."""

PROMPT_TEMPLATE = """You are a patient Japanese tutor for a beginner (about JLPT N5, knows kana and ~40 kanji, learns best through sentence frames rather than rote rules).

The learner highlighted this text: {text}
{context_line}
Dictionary entry (JMdict): {dictionary}

In 2-4 short sentences, plain language:
1. What it means here and any nuance a dictionary line misses.
2. If a particle or conjugation matters, name it and its role simply.
3. Note the register (casual/polite) if relevant.
Keep it short. No long grammar lectures. If you are unsure, say so."""


def build_prompt(text: str, dictionary_entry=None, sentence: str = "") -> str:
    context_line = f"It appeared in this sentence: {sentence}\n" if sentence else ""
    return PROMPT_TEMPLATE.format(
        text=text,
        context_line=context_line,
        dictionary=dictionary_entry or "(no entry found)",
    )


def explain(registry, text: str, dictionary_entry=None, sentence: str = "",
            provider: str | None = None) -> dict:
    prov = registry.get(provider)
    prompt = build_prompt(text, dictionary_entry, sentence)
    answer = prov.generate(prompt)
    return {"provider": prov.name, "text": text, "explanation": answer}
