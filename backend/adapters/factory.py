"""Builds the router from settings. Fakes by default; real models are opt-in (PRODUCT.md §12).

With ``BOOKAPP_MODEL_ADAPTERS=real`` the prompt writer (``director``) and the image model go
through OpenRouter. There's no fallback provider yet. Roles that are skipped for now
(extraction, edit parsing, embeddings; DEFERRED.md) stay on fakes, since nothing calls them.
"""

from pathlib import Path

import httpx2

from adapters.fake import REPO_FIXTURES_DIR, FakeEmbedder, FakeImageModel, FakeLLM
from adapters.fake.recorder import FixtureRecorder
from adapters.openrouter import OpenRouterClient, OpenRouterImageModel, OpenRouterLLM
from adapters.protocols import LLM, ImageModel
from adapters.router import LLMRole, ModelRouter, Route
from app.settings import ModelAdapters, Settings

# The HTTP client gives up a little after the router does, so the router's timeout decides.
_HTTP_GRACE_S = 5.0


def build_router(
    settings: Settings,
    *,
    http: httpx2.AsyncClient | None = None,
    record_fixtures_to: Path | None = None,
) -> ModelRouter:
    """``http`` is used for real model calls (one is made on first use when it's None).
    ``record_fixtures_to`` saves every prompt-writer answer as a fake-LLM fixture."""
    timeout = settings.model_timeout_s
    dirs = [REPO_FIXTURES_DIR]
    if settings.fake_fixtures_dir is not None:
        dirs.insert(0, settings.fake_fixtures_dir)  # recorded fixtures win
    fake_llm = FakeLLM(fixture_dirs=dirs)

    director: LLM
    image: ImageModel
    match settings.model_adapters:
        case ModelAdapters.FAKE:
            director, image = fake_llm, FakeImageModel()
        case ModelAdapters.REAL:
            if settings.openrouter_api_key is None:  # Settings checks this too
                msg = "BOOKAPP_OPENROUTER_API_KEY is required for real adapters"
                raise ValueError(msg)
            client = OpenRouterClient(
                settings.openrouter_api_key,
                base_url=settings.openrouter_base_url,
                http=http,
                timeout_s=timeout + _HTTP_GRACE_S,
            )
            director = OpenRouterLLM(client, settings.prompt_model)
            image = OpenRouterImageModel(
                client,
                settings.image_model,
                aspect_ratio=settings.image_aspect_ratio,
                resolution=settings.image_resolution,
            )
    if record_fixtures_to is not None:
        director = FixtureRecorder(director, record_fixtures_to)

    llm: dict[LLMRole, Route[LLM]] = {
        role: Route(primary=fake_llm, timeout_s=timeout) for role in LLMRole
    }
    llm[LLMRole.DIRECTOR] = Route(primary=director, timeout_s=timeout)
    return ModelRouter(
        llm=llm,
        embedding=Route(primary=FakeEmbedder(), timeout_s=timeout),
        image=Route(primary=image, timeout_s=timeout),
    )
