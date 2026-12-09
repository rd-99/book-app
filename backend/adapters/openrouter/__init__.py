"""Real models through OpenRouter: opt-in with ``BOOKAPP_MODEL_ADAPTERS=real`` (PRODUCT.md §12)."""

from adapters.openrouter.client import OpenRouterClient
from adapters.openrouter.image import OpenRouterImageModel
from adapters.openrouter.llm import OpenRouterLLM, model_ref

__all__ = ["OpenRouterClient", "OpenRouterImageModel", "OpenRouterLLM", "model_ref"]
