"""A provider that fails while its answer is being read (review 2026-12, F-25).

Stub clients only: no live call.
"""

import anthropic
import httpx2
import pytest

from atlas.pipeline.stages import StageError
from atlas.providers.anthropic_conversation import AnthropicConversationModel
from atlas.providers.anthropic_image import AnthropicImageReader
from atlas.providers.base import ConversationFailed, ImageReadFailed
from tests import test_anthropic_model as extraction
from tests import test_conversation_model as conversation
from tests.test_journal_pages import reading


def midway() -> list[Exception]:
    """An error event inside a stream that had begun carries the response's status,
    200; a connection that drops is not one of the SDK's own errors at all."""
    return [conversation.status_error(200), httpx2.ReadError("an invented fault")]


@pytest.mark.parametrize("error", midway())
def test_a_reply_that_breaks_while_it_is_read_is_the_provider_being_unavailable(
    error: Exception,
) -> None:
    model = AnthropicConversationModel(None, client=conversation.StubClient([], fail=error))
    with pytest.raises(ConversationFailed) as raised:
        model.complete(conversation.request())
    assert raised.value.code == "model_unavailable"
    with pytest.raises(ConversationFailed) as raised:
        list(model.stream(conversation.request()))
    assert raised.value.code == "model_unavailable"


@pytest.mark.parametrize("error", midway())
def test_an_extraction_that_breaks_while_it_is_read_is_tried_again(error: Exception) -> None:
    with pytest.raises(StageError) as raised:
        extraction.adapter(extraction.StubClient(error)).call(extraction.request())
    assert (raised.value.code, raised.value.retryable) == ("model_unavailable", True)


@pytest.mark.parametrize("error", midway())
def test_a_page_reading_that_breaks_while_it_is_read_is_tried_again(error: Exception) -> None:
    with pytest.raises(ImageReadFailed) as raised:
        AnthropicImageReader(None, client=extraction.StubClient(error)).read(reading())
    assert (raised.value.code, raised.value.retryable) == ("model_unavailable", True)


def test_a_request_the_provider_refuses_outright_is_still_not_tried_again() -> None:
    refused = extraction.api_error(anthropic.BadRequestError, 400)
    with pytest.raises(StageError) as raised:
        extraction.adapter(extraction.StubClient(refused)).call(extraction.request())
    assert (raised.value.code, raised.value.retryable) == ("model_rejected_request", False)
