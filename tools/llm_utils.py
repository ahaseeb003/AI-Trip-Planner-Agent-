from typing import Iterable, Sequence

from langchain_core.messages import BaseMessage
from langchain_openai import ChatOpenAI

from config.settings import settings


class LLMUnavailableError(RuntimeError):
    """Raised when no working LLM configuration is available."""


def _build_llm(model_name: str) -> ChatOpenAI:
    return ChatOpenAI(
        model=model_name,
        temperature=settings.LLM_TEMPERATURE,
        api_key=settings.OPENROUTER_API_KEY,
        base_url=settings.OPENROUTER_BASE_URL,
        max_retries=settings.LLM_MAX_RETRIES,
    )


def invoke_openrouter(messages: Sequence[BaseMessage]):
    """Invoke the primary OpenRouter model, then a fallback if configured."""
    if not settings.OPENROUTER_API_KEY:
        raise LLMUnavailableError("OPENROUTER_API_KEY is missing.")

    attempts: Iterable[str] = [settings.MODEL_NAME]
    if settings.FALLBACK_MODEL_NAME and settings.FALLBACK_MODEL_NAME != settings.MODEL_NAME:
        attempts = [settings.MODEL_NAME, settings.FALLBACK_MODEL_NAME]

    last_error = None
    for model_name in attempts:
        try:
            llm = _build_llm(model_name)
            return llm.invoke(list(messages))
        except Exception as exc:  # pragma: no cover - network/provider behavior
            last_error = exc
            continue

    raise LLMUnavailableError(f"LLM invocation failed: {last_error}")
