from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8001/v1", api_key="no-key")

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
        text = text.split("```json", 2)[1].rsplit("```", 1)[0]
    
    return text.strip()

def parse_document(text):
    res = client.chat.completions.create(
        model="local",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
        temperature=0,
        response_format={"type": "json_object"},
    )
    print(safe_parse(res.choices[0].message.content))
    return safe_parse(res.choices[0].message.content)