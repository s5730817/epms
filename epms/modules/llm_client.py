import logging
from openai import OpenAI, OpenAIError
from dotenv import load_dotenv
import json
import os
import requests
from pathlib import Path

logger = logging.getLogger(__name__)
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=ENV_FILE, override=True)
LOCAL_INFERENCE_URL = os.getenv("local_inference_url")
INFERENCE_API_KEY = os.getenv("inference_api_key")
DUMMY_PARSING = os.getenv("EPMS_DUMMY_PARSING", "").lower() in {
    "1",
    "true",
    "yes",
    "on",
}

client = None if DUMMY_PARSING else OpenAI(
    base_url=LOCAL_INFERENCE_URL + "/v1",
    api_key=INFERENCE_API_KEY,
)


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
    if DUMMY_PARSING:
        return True
    try:
        req_headers = {
            "User-Agent": "Mozilla/5.0",
            "Accept-Encoding": "identity",
        }
        res = requests.get(LOCAL_INFERENCE_URL + "/v1/models", timeout=3, headers=req_headers)
    except requests.exceptions.ConnectionError:
        return False
    except requests.exceptions.Timeout:
        return False
    return res.status_code == 200

def parse_document(text):
    if DUMMY_PARSING:
        return {
            "component_type": "Dummy electronic component",
            "voltage_range": "3.0 V - 5.5 V",
            "operating_temperature": "-40 C to +85 C",
            "note": "Dummy data generated without an LLM",
        }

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
    except OpenAIError as e:
        logger.error("LLM request failed (%s)", type(e).__name__)
        return None

    if not res.choices or not res.choices[0].message.content:
        logger.error("LLM returned an empty response")
        return None

    try:
        return safe_parse(res.choices[0].message.content)
    except ValueError as e:
        logger.error("LLM returned invalid JSON (%s)", type(e).__name__)
        return None