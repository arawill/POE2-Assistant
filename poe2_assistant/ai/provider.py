"""AI provider abstraction with a safe mock fallback."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Protocol


class AIProvider(Protocol):
    configured: bool

    def generate(self, system_prompt: str, user_message: str, context: dict[str, object]) -> str:
        ...


@dataclass
class MockAIProvider:
    configured: bool = True

    def generate(self, system_prompt: str, user_message: str, context: dict[str, object]) -> str:
        lower = user_message.casefold()
        if "currency" in lower or "currenc" in lower:
            currencies = context.get("currencies") or {}
            if isinstance(currencies, dict) and currencies:
                top = ", ".join(f"{name}: {amount}" for name, amount in list(currencies.items())[:6])
                return f"Modo mock. Veo estas currencies: {top}."
            return "Modo mock. Todavia no tengo una lectura valida de currencies."
        if "item" in lower or "objeto" in lower:
            item = context.get("last_item")
            if isinstance(item, dict):
                data = item.get("item", {})
                if isinstance(data, dict):
                    name = data.get("name") or data.get("base_type") or "item desconocido"
                    return f"Modo mock. El ultimo item escaneado es {name}."
            return "Modo mock. No tengo ningun item copiado todavia."
        return "Modo mock activo. Puedo leer estado local, pero la IA online no esta configurada."


class OpenAIProvider:
    def __init__(self, model: str | None = None, api_key: str | None = None) -> None:
        self.model = model or "gpt-4.1-mini"
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        self.configured = bool(self.api_key)

    def generate(self, system_prompt: str, user_message: str, context: dict[str, object]) -> str:
        if not self.configured:
            return "IA no configurada. Falta OPENAI_API_KEY."
        try:
            from openai import OpenAI
        except ImportError:
            return "IA no configurada. Falta instalar el paquete openai."

        client = OpenAI(api_key=self.api_key)
        prompt = (
            f"{system_prompt}\n\n"
            "Contexto local resumido en JSON-like:\n"
            f"{context}\n\n"
            f"Usuario: {user_message}"
        )
        response = client.responses.create(
            model=self.model,
            input=prompt,
        )
        output_text = getattr(response, "output_text", None)
        if output_text:
            return str(output_text)
        return str(response)


def load_dotenv_if_present(path: str = ".env") -> None:
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as file:
        for line in file:
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, value = stripped.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def create_provider(settings: dict[str, object], mock: bool = False) -> AIProvider:
    load_dotenv_if_present()
    ai_settings = settings.get("ai", {}) if isinstance(settings, dict) else {}
    model = ai_settings.get("model") if isinstance(ai_settings, dict) else None
    if mock:
        return MockAIProvider()
    provider = OpenAIProvider(model=str(model) if model else None)
    return provider if provider.configured else MockAIProvider()
