"""Builds the router from settings. Fakes by default; real adapters are opt-in (RUT-37)."""

from adapters.fake import REPO_FIXTURES_DIR, FakeEmbedder, FakeImageModel, FakeLLM
from adapters.router import LLMRole, ModelRouter, Route
from app.settings import ModelAdapters, Settings


def build_router(settings: Settings) -> ModelRouter:
    match settings.model_adapters:
        case ModelAdapters.FAKE:
            dirs = [REPO_FIXTURES_DIR]
            if settings.fake_fixtures_dir is not None:
                dirs.insert(0, settings.fake_fixtures_dir)  # recorded fixtures win
            llm = FakeLLM(fixture_dirs=dirs)
            timeout = settings.model_timeout_s
            return ModelRouter(
                llm={role: Route(primary=llm, timeout_s=timeout) for role in LLMRole},
                embedding=Route(primary=FakeEmbedder(), timeout_s=timeout),
                image=Route(primary=FakeImageModel(), timeout_s=timeout),
            )
