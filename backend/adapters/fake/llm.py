"""Fake LLM: fixture outputs when recorded, deterministic placeholders otherwise. $0, offline.

Fixtures live at ``<dir>/<prompt_id>/v<prompt_version>/<input_hash>.json`` and hold the output
JSON. Directories are searched in order. Book-derived fixtures contain quotes, so they belong in
the git-ignored directory named by ``BOOKAPP_FAKE_FIXTURES_DIR``, never in the repo.
"""

import asyncio
import hashlib
import itertools
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, ValidationError

from adapters.errors import FixtureMismatchError
from adapters.fake.placeholder import placeholder
from adapters.types import (
    BatchItem,
    BatchState,
    BatchStatus,
    LLMRequest,
    LLMResult,
    ModelRef,
    Usage,
)

FAKE_LLM = ModelRef(provider="fake", model="fake-llm", version="1")
CHARS_PER_TOKEN = 4  # rough, but deterministic


def fixture_path(directory: Path, request: LLMRequest) -> Path:
    return (
        directory
        / request.prompt_id
        / f"v{request.prompt_version}"
        / f"{request.input_hash()}.json"
    )


def _tokens(text: str) -> int:
    return len(text) // CHARS_PER_TOKEN + 1


class FakeLLM:
    def __init__(self, fixture_dirs: Sequence[Path] = ()) -> None:
        self._fixture_dirs = tuple(fixture_dirs)
        self._batches: dict[str, tuple[BatchItem, ...]] = {}
        self._batch_counter = itertools.count(1)

    @property
    def model(self) -> ModelRef:
        return FAKE_LLM

    async def generate[T: BaseModel](self, request: LLMRequest, schema: type[T]) -> LLMResult[T]:
        output = await self._output(request, schema)
        prompt_text = request.system + "".join(message.content for message in request.messages)
        usage = Usage(
            input_tokens=_tokens(prompt_text),
            output_tokens=_tokens(output.model_dump_json()),
            cost_usd=Decimal(0),
        )
        return LLMResult(output=output, model=FAKE_LLM, usage=usage)

    async def _output[T: BaseModel](self, request: LLMRequest, schema: type[T]) -> T:
        for directory in self._fixture_dirs:
            path = fixture_path(directory, request)
            try:
                raw = await asyncio.to_thread(path.read_bytes)
            except FileNotFoundError:
                continue
            try:
                return schema.model_validate_json(raw)
            except ValidationError as error:
                msg = f"Fixture {path} doesn't match {schema.__name__}; re-record it: {error}"
                raise FixtureMismatchError(msg) from error
        return placeholder(schema, seed=f"{request.prompt_key}:{request.input_hash()}")

    async def submit_batch(self, items: Sequence[BatchItem], schema: type[BaseModel]) -> str:
        ids = [item.custom_id for item in items]
        if len(set(ids)) != len(ids):
            msg = "custom_id values in a batch must be unique"
            raise ValueError(msg)
        # Deterministic id: a counter plus a hash of the contents, never a random UUID.
        digest = hashlib.sha256(
            "".join(f"{item.custom_id}:{item.request.input_hash()}" for item in items).encode()
        ).hexdigest()[:12]
        batch_id = f"fakebatch-{next(self._batch_counter)}-{digest}"
        self._batches[batch_id] = tuple(items)
        return batch_id

    async def poll_batch[T: BaseModel](self, batch_id: str, schema: type[T]) -> BatchStatus[T]:
        """Fake batches complete on the first poll. They live in this process's memory only."""
        items = self._batches[batch_id]
        results: dict[str, LLMResult[T] | Exception] = {}
        for item in items:
            results[item.custom_id] = await self.generate(item.request, schema)
        return BatchStatus(state=BatchState.COMPLETED, results=results)
