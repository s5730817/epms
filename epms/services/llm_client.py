import logging
from weakref import finalize
from openai import BadRequestError, OpenAI, OpenAIError
import json
import requests
from flask import current_app

logger = logging.getLogger(__name__)
def init_llm(app):
    client = None if app.config["DUMMY_PARSING"] else OpenAI(
        base_url=f'{app.config["LOCAL_INFERENCE_URL"]}/v1',
        api_key=app.config["INFERENCE_API_KEY"],
    )
    app.extensions["llm_client"] = client
    if client is not None:
        finalize(app, client.close)


SYSTEM_PROMPT = """You are an expert in electronic components.
You are given a datasheet (1 page at a time) for an electronic part.
Datasheets are ad-hoc, so your job is to extract most valuable part data for stock tracking system.
This data may include:
- Metrics ranges (e.g. voltage/current)
- Key specification
- Temperature ranges
If the datasheet does not include this information - only return what you could find.
You must only retrieve essential information, text only (no diagrams/tables)
Return as JSON only."""

def safe_parse(raw: str) -> dict:
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if (
            len(lines) < 3
            or lines[0].strip().lower() not in ("```", "```json")
            or lines[-1].strip() != "```"
        ):
            raise ValueError("Invalid JSON code fence")
        text = "\n".join(lines[1:-1])

    value = json.loads(text)
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    return value

def is_alive():
    if current_app.config["DUMMY_PARSING"]:
        return True
    local_inference_url = current_app.config["LOCAL_INFERENCE_URL"]
    try:
        req_headers = {
            "User-Agent": "Mozilla/5.0",
            "Accept-Encoding": "identity",
            "Authorization": f'Bearer {current_app.config["INFERENCE_API_KEY"]}',
        }
        res = requests.get(local_inference_url + "/v1/models", timeout=3, headers=req_headers)
    except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
        logger.error("LLM health check failed (%s)", type(e).__name__)
        return False
    if res.status_code != 200:
        logger.error("LLM health check returned HTTP %d", res.status_code)
    return res.status_code == 200


def _split_and_parse(client, text, depth):
    if len(text) < 2 or depth >= 8:
        logger.error("LLM context is too small to parse the remaining text")
        return None

    midpoint = len(text) // 2
    split_at = text.rfind("\n", max(1, midpoint // 2), midpoint)
    if split_at == -1:
        split_at = text.rfind(" ", max(1, midpoint // 2), midpoint)
    if split_at == -1:
        split_at = midpoint

    first = _parse_chunk(client, text[:split_at], depth + 1)
    if first is None:
        return None
    second = _parse_chunk(client, text[split_at:], depth + 1)
    if second is None:
        return None
    for key, value in second.items():
        first.setdefault(key, value)
    return first


def _parse_chunk(client, text, depth=0):
    try:
        res = client.chat.completions.create(
            model="local",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": text},
            ],
            temperature=0,
            response_format={"type": "json_object"},
        )
    except BadRequestError as e:
        if isinstance(e.body, dict) and e.body.get("code") == "context_length_exceeded":
            logger.info("LLM input exceeds the context limit; splitting the text")
            return _split_and_parse(client, text, depth)
        logger.error("LLM request failed (%s)", type(e).__name__)
        return None
    except OpenAIError as e:
        logger.error("LLM request failed (%s)", type(e).__name__)
        return None

    if res.choices and res.choices[0].finish_reason == "length":
        logger.info("LLM response reached the context limit; splitting the text")
        return _split_and_parse(client, text, depth)

    if not res.choices or not res.choices[0].message.content:
        logger.error("LLM returned an empty response")
        return None

    try:
        return safe_parse(res.choices[0].message.content)
    except ValueError as e:
        logger.error("LLM returned invalid JSON (%s)", type(e).__name__)
        return None


def parse_document(text):
    if current_app.config["DUMMY_PARSING"]:
        return {
            "component_type": "Dummy electronic component",
            "voltage_range": "3.0 V - 5.5 V",
            "operating_temperature": "-40 C to +85 C",
            "note": "Dummy data generated without an LLM",
        }

    client = current_app.extensions["llm_client"]
    if client is None:
        raise RuntimeError("LLM client is required when dummy parsing is disabled")
    return _parse_chunk(client, text)