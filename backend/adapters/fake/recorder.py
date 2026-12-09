"""Records a real LLM's answers as fake-LLM fixtures (``bookapp render --record-fixtures``).

Each successful answer is written where ``FakeLLM`` looks for it, so the same request later gives
the same answer on fakes, offline and at $0. The answers come from book text, so the directory
must be the git-ignored one from ``BOOKAPP_FAKE_FIXTURES_DIR``.
"""

import asyncio
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel

from adapters.fake.llm import fixture_path
from adapters.protocols import LLM
from adapters.types import BatchItem, BatchStatus, LLMRequest, LLMResult, ModelRef


class FixtureRecorder:
    def __init__(self, llm: LLM, directory: Path) -> None:
        self._llm = llm
        self._directory = directory
        self.recorded: list[Path] = []

    @property
    def model(self) -> ModelRef:
        return self._llm.model

    async def generate[T: BaseModel](self, request: LLMRequest, schema: type[T]) -> LLMResult[T]:
        result = await self._llm.generate(request, schema)
        path = fixture_path(self._directory, request)
        await asyncio.to_thread(_write, path, result.output.model_dump_json(indent=2) + "\n")
        self.recorded.append(path)
        return result

    async def submit_batch(self, items: Sequence[BatchItem], schema: type[BaseModel]) -> str:
        return await self._llm.submit_batch(items, schema)

    async def poll_batch[T: BaseModel](self, batch_id: str, schema: type[T]) -> BatchStatus[T]:
        return await self._llm.poll_batch(batch_id, schema)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
