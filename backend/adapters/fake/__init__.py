"""Fake adapters: deterministic, offline, $0. The default everywhere (PRODUCT.md §12)."""

from pathlib import Path

from adapters.fake.embedder import FAKE_EMBEDDER, FakeEmbedder, fake_vector
from adapters.fake.llm import FAKE_LLM, FakeLLM, fixture_path
from adapters.fake.placeholder import placeholder

# Synthetic fixtures checked into the repo. Book-derived ones go in BOOKAPP_FAKE_FIXTURES_DIR.
REPO_FIXTURES_DIR = Path(__file__).parent / "fixtures"

__all__ = [
    "FAKE_EMBEDDER",
    "FAKE_LLM",
    "REPO_FIXTURES_DIR",
    "FakeEmbedder",
    "FakeLLM",
    "fake_vector",
    "fixture_path",
    "placeholder",
]
