"""Small builders shared by the adapter tests."""

from adapters import LLMRequest, Message


def request(content: str = "Who is in the room?", *, prompt_id: str = "demo") -> LLMRequest:
    return LLMRequest(
        prompt_id=prompt_id,
        prompt_version=1,
        system="Answer with the schema.",
        messages=(Message(role="user", content=content),),
    )
