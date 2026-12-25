from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from openai import OpenAIError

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
        ([SimpleNamespace(message=SimpleNamespace(content=None))], None),
        ([SimpleNamespace(message=SimpleNamespace(content=""))], None),
        ([SimpleNamespace(message=SimpleNamespace(content="[]"))], None),
        ([SimpleNamespace(message=SimpleNamespace(content='```\n{"x": 1}\n```'))], {"x": 1}),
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
