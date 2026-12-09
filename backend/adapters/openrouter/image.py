"""A real image model through OpenRouter's Images API, ``POST /images`` (PRODUCT.md §10).

Simple path: a prompt in, one image out. No reference images and no edits (DEFERRED.md §10).

The Images API takes no seed for Gemini image models, so ``ImageRequest.seed`` isn't sent.
Variants still differ, because these models don't draw the same image twice.
"""

import base64
import binascii

from adapters.errors import ProviderError, RefusalError
from adapters.image_size import UnknownImageError, image_size
from adapters.openrouter.client import JSON, OpenRouterClient, usage_of
from adapters.openrouter.llm import model_ref
from adapters.types import ImageRequest, ImageResult, ModelRef

# Portrait, for an iPhone held upright (PRODUCT.md §11); 1K keeps cost and latency down.
DEFAULT_ASPECT_RATIO = "3:4"
DEFAULT_RESOLUTION = "1K"


class OpenRouterImageModel:
    def __init__(
        self,
        client: OpenRouterClient,
        model_id: str,
        *,
        aspect_ratio: str = DEFAULT_ASPECT_RATIO,
        resolution: str = DEFAULT_RESOLUTION,
    ) -> None:
        self._client = client
        self._model = model_ref(model_id)
        self._aspect_ratio = aspect_ratio
        self._resolution = resolution

    @property
    def model(self) -> ModelRef:
        return self._model

    def body(self, request: ImageRequest) -> JSON:
        return {
            "model": self._model.model,
            "prompt": request.prompt,
            "aspect_ratio": self._aspect_ratio,
            "resolution": self._resolution,
            "n": 1,
            "response_format": "b64_json",  # the image comes back inline, not as a signed URL
        }

    async def render(self, request: ImageRequest) -> ImageResult:
        payload = await self._client.post("/images", self.body(request))
        usage = usage_of(payload)
        data = payload.get("data")
        item = data[0] if isinstance(data, list) and data else None
        encoded = item.get("b64_json") if isinstance(item, dict) else None
        if not isinstance(encoded, str) or not encoded:
            # Gemini image models answer a declined prompt with text and no image.
            msg = f"{self._model} returned no image"
            raise RefusalError(msg, usage=usage)
        try:
            image = base64.b64decode(encoded, validate=True)
            media_type, width, height = image_size(image)
        except (binascii.Error, UnknownImageError) as error:
            msg = f"{self._model} returned an unreadable image ({error})"
            raise ProviderError(msg, usage=usage) from None
        return ImageResult(
            image=image,
            media_type=media_type,
            width=width,
            height=height,
            model=self._model,
            usage=usage,
        )
