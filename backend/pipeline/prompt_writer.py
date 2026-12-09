"""The prompt writer: text window → image prompt, in one LLM call (PRODUCT.md §8, §10).

The call goes through the router's ``director`` role, so it runs on the fake LLM by default. The
window's paragraphs are numbered for the model, and it answers with a number, never with copied
text. The answer schema bounds that number to the window, so a reply outside it is invalid output
and the router falls back.
"""

from dataclasses import dataclass
from functools import cache
from pathlib import Path

from pydantic import BaseModel, Field, create_model

from adapters import LLMRequest, LLMRole, Message, ModelRef, ModelRouter, Routed
from pipeline.window import WINDOW_VERSION, TextWindow

PROMPT_ID = "prompt_writer"
PROMPT_VERSION = 1  # bump with a new prompts/prompt_writer@vN.md file
PROMPT_PATH = Path(__file__).parent / "prompts" / f"{PROMPT_ID}@v{PROMPT_VERSION}.md"
MAX_OUTPUT_TOKENS = 1_024
READER_IS_HERE = "<<< The reader is here. Nothing after this point has been read. >>>"
# Added when the image model refused the first prompt (PRODUCT.md §10 "Failure handling").
RESTRAINED = (
    "Note: the image model declined the previous prompt for this passage. Write a more "
    "restrained prompt for the same moment: keep the people, place and mood, and imply "
    "rather than show anything the model may have declined."
)


@cache
def system_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


class PromptWriterAnswer(BaseModel):
    """What the model returns. ``answer_schema`` narrows ``moment`` to the window's size."""

    moment: int = Field(ge=1, description="Number of the paragraph drawn")
    image_prompt: str = Field(min_length=1, description="The prompt for the image model")
    avoid: list[str] = Field(description="Short phrases the image model must avoid")


@cache
def answer_schema(paragraph_count: int) -> type[PromptWriterAnswer]:
    """``PromptWriterAnswer`` with ``moment`` limited to 1..``paragraph_count``."""
    if paragraph_count < 1:
        msg = "a window has at least one paragraph"
        raise ValueError(msg)
    return create_model(
        "PromptWriterAnswer",
        __base__=PromptWriterAnswer,
        moment=(
            int,
            Field(ge=1, le=paragraph_count, description="Number of the paragraph drawn"),
        ),
    )


@dataclass(frozen=True, slots=True)
class ScenePrompt:
    """Server-only: the prompt may echo the book's wording, so no API returns it (§12)."""

    seq: int  # the paragraph drawn, in book order (never past the cutoff)
    prompt: str
    avoid: tuple[str, ...]
    model: ModelRef
    window_version: int = WINDOW_VERSION


def build_request(
    window: TextWindow, *, style_prompt: str, tweak: str | None = None, restrained: bool = False
) -> LLMRequest:
    """The exact request for this window, style and tweak. The same inputs give the same hash."""
    numbered = "\n\n".join(
        f"[{number}] {paragraph.text}" for number, paragraph in enumerate(window.paragraphs, 1)
    )
    content = (
        f"Book: {window.book_title}\n"
        f"Chapter: {window.chapter_title or '(untitled)'}\n\n"
        f"Passage ({len(window.paragraphs)} paragraphs):\n\n{numbered}\n\n{READER_IS_HERE}\n\n"
        f"Style: {style_prompt}\n"
        f"Tweak: {tweak or 'none'}"
    )
    if restrained:
        content += f"\n\n{RESTRAINED}"
    return LLMRequest(
        prompt_id=PROMPT_ID,
        prompt_version=PROMPT_VERSION,
        system=system_prompt(),
        messages=(Message(role="user", content=content),),
        max_output_tokens=MAX_OUTPUT_TOKENS,
    )


async def write_prompt(
    router: ModelRouter,
    window: TextWindow,
    *,
    style_prompt: str,
    tweak: str | None = None,
    restrained: bool = False,
) -> Routed[ScenePrompt]:
    """One prompt-writer call. Raises the router's errors (``AllProvidersFailedError``,
    ``RateLimitedError``) unchanged. ``restrained`` asks again after an image-model refusal."""
    request = build_request(window, style_prompt=style_prompt, tweak=tweak, restrained=restrained)
    routed = await router.generate(LLMRole.DIRECTOR, request, answer_schema(len(window.paragraphs)))
    answer = routed.result.output
    scene = ScenePrompt(
        seq=window.paragraphs[answer.moment - 1].seq,
        prompt=answer.image_prompt,
        avoid=tuple(answer.avoid),
        model=routed.result.model,
    )
    return Routed(scene, routed.attempts)
