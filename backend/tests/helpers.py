"""Small helpers shared by the tests."""

from pathlib import Path

from adapters import LLMRequest, Message


def request(content: str = "Who is in the room?", *, prompt_id: str = "demo") -> LLMRequest:
    return LLMRequest(
        prompt_id=prompt_id,
        prompt_version=1,
        system="Answer with the schema.",
        messages=(Message(role="user", content=content),),
    )


def stored_files(root: Path) -> list[str]:
    """Every file under ``root``, relative and sorted (for local storage assertions)."""
    return sorted(str(path.relative_to(root)) for path in root.rglob("*") if path.is_file())
