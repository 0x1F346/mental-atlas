"""Claude adapter for reading a photographed page into text.

Checked against the Anthropic vision documentation on 2026-12-08: the image goes in
the user message as a base64 `image` block, before the text that asks about it. JPEG,
PNG, GIF and WebP are accepted, up to 10 MB each once encoded. The request is streamed,
like every other call here. No fallback model is asked for: a page that is declined
stays unread and the owner types it.
"""

import base64
from typing import Any

import anthropic

from atlas.providers import metering
from atlas.providers.anthropic_model import TRANSPORT_ERRORS, broke_midway
from atlas.providers.base import ImageReadFailed, ImageReading, ImageReadRequest

MEDIA_TYPES = frozenset({"image/jpeg", "image/png", "image/gif", "image/webp"})
# The limit is on the encoded image; base64 makes it a third larger than the file.
MAX_ENCODED_BYTES = 10 * 1024 * 1024
ASK = "Read this page."
_USAGE = (
    "input_tokens",
    "output_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
)


def _failure(error: Exception) -> ImageReadFailed:
    if isinstance(error, anthropic.APIStatusError):
        if error.status_code in (401, 403):
            return ImageReadFailed("model_auth_failed")
        if error.status_code == 429 or error.status_code >= 500 or broke_midway(error):
            return ImageReadFailed("model_unavailable", retryable=True)
        return ImageReadFailed("model_rejected_request")
    return ImageReadFailed("model_unavailable", retryable=True)


class AnthropicImageReader:
    def __init__(self, api_key: str | None, *, client: Any | None = None) -> None:
        self._client = client or anthropic.Anthropic(api_key=api_key, max_retries=2)

    def read(self, request: ImageReadRequest) -> ImageReading:
        if request.media_type not in MEDIA_TYPES:
            raise ImageReadFailed("image_type_unsupported")
        encoded = base64.standard_b64encode(request.image).decode("ascii")
        if len(encoded) > MAX_ENCODED_BYTES:
            raise ImageReadFailed("image_too_large")
        params: dict[str, Any] = {
            "model": request.model,
            "max_tokens": request.max_tokens,
            "system": request.system,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": request.media_type,
                                "data": encoded,
                            },
                        },
                        {"type": "text", "text": ASK},
                    ],
                }
            ],
        }
        try:
            with self._client.messages.stream(**params) as stream:
                message: Any = stream.get_final_message()
        except (anthropic.APIError, *TRANSPORT_ERRORS) as error:
            raise _failure(error) from error
        usage = {name: int(getattr(message.usage, name, 0) or 0) for name in _USAGE}
        # Reported before the checks: a refused or cut-off reading is still paid for.
        metering.record_model_call("anthropic", str(message.model), request.purpose, usage)
        if message.stop_reason == "refusal":
            raise ImageReadFailed("model_refused")
        if message.stop_reason == "max_tokens":
            raise ImageReadFailed("model_output_truncated")
        text = "".join(block.text for block in message.content if block.type == "text")
        return ImageReading(text=text, model=str(message.model), usage=usage)
