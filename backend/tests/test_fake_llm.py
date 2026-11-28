import os
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import BaseModel

from adapters import BatchItem, BatchState, FixtureMismatchError
from adapters.fake import FAKE_LLM, FakeLLM, fixture_path
from tests.helpers import request

pytestmark = pytest.mark.anyio

BACKEND_DIR = Path(__file__).resolve().parent.parent


class People(BaseModel):
    names: list[str]
    count: int


async def test_same_request_gives_byte_identical_output() -> None:
    first = await FakeLLM().generate(request(), People)
    second = await FakeLLM().generate(request(), People)
    assert first.output.model_dump_json() == second.output.model_dump_json()
    assert first.usage == second.usage


async def test_different_request_gives_different_output() -> None:
    first = await FakeLLM().generate(request("one"), People)
    second = await FakeLLM().generate(request("two"), People)
    assert first.output != second.output


async def test_fake_costs_nothing_and_names_itself() -> None:
    result = await FakeLLM().generate(request(), People)
    assert result.usage.cost_usd == 0
    assert result.usage.input_tokens > 0
    assert result.model == FAKE_LLM


async def test_fixture_is_used_when_present(tmp_path: Path) -> None:
    path = fixture_path(tmp_path, request())
    path.parent.mkdir(parents=True)
    path.write_text('{"names": ["Elena", "Kael"], "count": 2}')
    result = await FakeLLM(fixture_dirs=[tmp_path]).generate(request(), People)
    assert result.output == People(names=["Elena", "Kael"], count=2)


async def test_first_fixture_dir_wins(tmp_path: Path) -> None:
    recorded, synthetic = tmp_path / "recorded", tmp_path / "synthetic"
    for directory, count in ((recorded, 1), (synthetic, 2)):
        path = fixture_path(directory, request())
        path.parent.mkdir(parents=True)
        path.write_text(f'{{"names": [], "count": {count}}}')
    result = await FakeLLM(fixture_dirs=[recorded, synthetic]).generate(request(), People)
    assert result.output.count == 1


async def test_stale_fixture_raises_instead_of_falling_back(tmp_path: Path) -> None:
    path = fixture_path(tmp_path, request())
    path.parent.mkdir(parents=True)
    path.write_text('{"names": "not a list"}')
    with pytest.raises(FixtureMismatchError):
        await FakeLLM(fixture_dirs=[tmp_path]).generate(request(), People)


async def test_batch_completes_with_the_same_results_as_generate() -> None:
    llm = FakeLLM()
    items = [BatchItem("ch1", request("one")), BatchItem("ch2", request("two"))]
    batch_id = await llm.submit_batch(items, People)
    status = await llm.poll_batch(batch_id, People)
    assert status.state is BatchState.COMPLETED
    assert set(status.results) == {"ch1", "ch2"}
    assert status.results["ch1"] == await llm.generate(request("one"), People)


async def test_batch_rejects_duplicate_ids() -> None:
    items = [BatchItem("same", request("one")), BatchItem("same", request("two"))]
    with pytest.raises(ValueError, match="unique"):
        await FakeLLM().submit_batch(items, People)


DIGEST_SCRIPT = """
import asyncio, hashlib
from pydantic import BaseModel
from adapters.fake import FakeEmbedder, FakeLLM
from tests.helpers import request

class People(BaseModel):
    names: list[str]
    count: int

async def main():
    out = await FakeLLM().generate(request(), People)
    vec = await FakeEmbedder().embed(["a beat"])
    blob = out.output.model_dump_json() + repr(vec.vectors)
    print(hashlib.sha256(blob.encode()).hexdigest())

asyncio.run(main())
"""


def test_fakes_are_identical_across_processes() -> None:
    """Different hash seeds, fresh interpreters: same bytes (nothing depends on hash())."""
    digests = set()
    for seed in ("1", "2"):
        env = {**os.environ, "PYTHONHASHSEED": seed}
        completed = subprocess.run(  # noqa: S603
            [sys.executable, "-c", DIGEST_SCRIPT],
            cwd=BACKEND_DIR,
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        digests.add(completed.stdout.strip())
    assert len(digests) == 1
