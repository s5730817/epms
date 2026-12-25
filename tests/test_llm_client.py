from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import httpx
import requests
from openai import BadRequestError, OpenAIError

from epms.services import llm_client


@pytest.mark.parametrize(
    "content",
    [
        '{"voltage": 5}',
        '```json\n{"voltage": 5}\n```',
        '```\n{"voltage": 5}\n```',
    ],
)
def test_safe_parse_accepts_json_objects(content):
    assert llm_client.safe_parse(content) == {"voltage": 5}


@pytest.mark.parametrize(
    "content",
    ["", "[]", "null", "{bad}", "```json\n{}\n", "```python\n{}\n```"],
)
def test_safe_parse_rejects_invalid_responses(content):
    with pytest.raises(ValueError):
        llm_client.safe_parse(content)


@pytest.mark.parametrize(
    "choices, expected",
    [
        ([], None),
        ([SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content=None))], None),
        ([SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content=""))], None),
        ([SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content="[]"))], None),
        ([SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content='```\n{"x": 1}\n```'))], {"x": 1}),
    ],
)
def test_parse_document_handles_response_content(app, choices, expected):
    create = Mock(return_value=SimpleNamespace(choices=choices))
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    app.config["DUMMY_PARSING"] = False
    app.extensions["llm_client"] = client

    assert llm_client.parse_document("datasheet") == expected


def test_parse_document_handles_request_error(app):
    create = Mock(side_effect=OpenAIError("request failed"))
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    app.config["DUMMY_PARSING"] = False
    app.extensions["llm_client"] = client

    assert llm_client.parse_document("datasheet") is None


@pytest.mark.parametrize("failure", ["truncated", "context_error"])
def test_parse_document_splits_and_merges_oversized_input(app, failure):
    request = httpx.Request("POST", "http://localhost/v1/chat/completions")
    response = httpx.Response(400, request=request)
    context_error = BadRequestError(
        "too large", response=response, body={"code": "context_length_exceeded"}
    )
    truncated = SimpleNamespace(choices=[
        SimpleNamespace(finish_reason="length", message=SimpleNamespace(content='{"incomplete":'))
    ])
    valid_first = SimpleNamespace(choices=[
        SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content='{"voltage": "5V"}'))
    ])
    valid_second = SimpleNamespace(choices=[
        SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content='{"voltage": "9V", "current": "1A"}'))
    ])
    create = Mock(side_effect=[
        truncated if failure == "truncated" else context_error, valid_first, valid_second
    ])
    app.config["DUMMY_PARSING"] = False
    app.extensions["llm_client"] = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )

    text = "first half\nsecond half"
    assert llm_client.parse_document(text) == {"voltage": "5V", "current": "1A"}
    chunks = [call.kwargs["messages"][1]["content"] for call in create.call_args_list[1:]]
    assert "".join(chunks) == text


def test_parse_document_does_not_retry_other_bad_requests(app):
    request = httpx.Request("POST", "http://localhost/v1/chat/completions")
    error = BadRequestError("invalid", response=httpx.Response(400, request=request),
                            body={"code": "other"})
    create = Mock(side_effect=error)
    app.config["DUMMY_PARSING"] = False
    app.extensions["llm_client"] = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )

    assert llm_client.parse_document("test") is None
    assert create.call_count == 1


def test_parse_document_stops_when_input_cannot_be_split(app):
    create = Mock(return_value=SimpleNamespace(choices=[
        SimpleNamespace(finish_reason="length", message=SimpleNamespace(content="{"))
    ]))
    app.config["DUMMY_PARSING"] = False
    app.extensions["llm_client"] = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )

    assert llm_client.parse_document("x") is None
    assert create.call_count == 1


def test_parse_document_does_not_return_partial_split_results(app):
    create = Mock(side_effect=[
        SimpleNamespace(choices=[SimpleNamespace(finish_reason="length")]),
        SimpleNamespace(choices=[
            SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content='{"voltage": "5V"}'))
        ]),
        OpenAIError("request failed"),
    ])
    app.config["DUMMY_PARSING"] = False
    app.extensions["llm_client"] = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )

    assert llm_client.parse_document("first half\nsecond half") is None


def test_health_check_authenticates_and_logs_failures(app, monkeypatch, caplog):
    app.config.update(DUMMY_PARSING=False, LOCAL_INFERENCE_URL="http://localhost:8080",
                      INFERENCE_API_KEY="test-key")
    get = Mock(return_value=SimpleNamespace(status_code=401))
    monkeypatch.setattr(llm_client.requests, "get", get)

    assert not llm_client.is_alive()
    assert get.call_args.kwargs["headers"]["Authorization"] == "Bearer test-key"
    assert "HTTP 401" in caplog.text
    assert "test-key" not in caplog.text

    get.side_effect = requests.exceptions.Timeout()
    assert not llm_client.is_alive()
    assert "Timeout" in caplog.text
