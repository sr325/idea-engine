"""Two-stage filter: free keyword check, then Claude for what's left."""
import json
import re

import anthropic

PAIN_PHRASES = [
    r"\bi wish\b", r"\bis there (a|an|any) (tool|app|service|way)\b", r"\banyone (know|use|recommend)\b",
    r"\bi'?d pay\b", r"\bwould pay\b", r"\bfrustrat", r"\bannoying\b", r"\bstruggl",
    r"\bhate (that|how|when)\b", r"\bpain point\b", r"\bwaste of time\b", r"\bmanual(ly)?\b",
    r"\bspreadsheet\b", r"\bhow do you (handle|manage|track)\b", r"\balternative to\b", r"\btoo expensive\b",
]
_PAIN_RE = re.compile("|".join(PAIN_PHRASES), re.IGNORECASE)

FIELDS = ["finance", "fitness", "legal", "medical", "property", "retail", "education",
          "software", "marketing", "hr", "other"]

PROMPT = """You screen notes and ideas for business opportunities.

Title: {title}
Body: {body}

Is this a real problem a product or service could solve?
Reply with JSON only:
{{"is_pain": true|false, "field": one of {fields}, "summary": "<one line: who has what problem>", "score": 1-10, "demand": 1-10, "target_audience": "<short phrase: who would pay, e.g. freelance designers, small restaurant owners>"}}
score = revenue potential (willingness to pay × pain intensity).
demand = market size (how many people have this problem)."""


def keyword_pass(item: dict) -> bool:
    return bool(_PAIN_RE.search(f"{item['title']} {item['body']}"))


def classify(client: anthropic.Anthropic, item: dict, model: str = "claude-haiku-4-5-20251001") -> dict:
    msg = client.messages.create(
        model=model,
        max_tokens=300,
        messages=[{"role": "user", "content": PROMPT.format(
            title=item["title"][:300], body=item["body"][:2000], fields=FIELDS)}],
    )
    text = msg.content[0].text
    match = re.search(r"\{.*\}", text, re.DOTALL)
    try:
        data = json.loads(match.group(0)) if match else {}
    except json.JSONDecodeError:
        data = {}
    return {
        "is_pain": bool(data.get("is_pain", False)),
        "field": data.get("field") if data.get("field") in FIELDS else "other",
        "summary": str(data.get("summary", ""))[:300],
        "score": max(1, min(10, int(data.get("score", 1) or 1))),
        "demand": max(1, min(10, int(data.get("demand", 1) or 1))),
        "target_audience": str(data.get("target_audience") or "")[:200],
    }
