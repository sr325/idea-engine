import json
import re

import anthropic

PLAN_PROMPT = """You are a sharp startup advisor. Someone described a problem below. Give them a direct, no-fluff business plan.

Problem:
{problem}

Return ONLY valid JSON with these 8 keys. Be concise — every sentence must add value. No padding, no repetition of the problem statement.

{{
  "solution": "2-3 sentences. What gets built, how it solves the problem. Plain language.",
  "arch_technical": "Mermaid graph TD diagram showing the technical architecture. Raw Mermaid syntax only — no backticks, no code fences. Start with 'graph TD'.",
  "arch_nontechnical": "3-4 short bullets showing how it works for a non-technical person. Start each with - ",
  "market_demand": "2-3 sentences. Who has this problem, rough size of the opportunity, one proof point (trend, analogue, search volume).",
  "sales_strategy": "2-3 sentences. Where to find the first 100 customers and how to close them.",
  "revenue_model": "2-3 sentences. Pricing model, price point, realistic year-1 revenue with one clear assumption.",
  "timeline": "5-6 milestones, one per line: - Month N: what ships.",
  "learning": "2-3 sentences. Key skills and insights the builder gains.",
  "impact": "1-2 sentences. What changes in the world if this succeeds."
}}

Rules:
- arch_technical must be valid Mermaid graph TD. Quote labels with spaces.
- Return raw JSON only. First character must be {{.
- No markdown, no code fences, no commentary outside the JSON."""

DEFAULT_MODEL = "claude-sonnet-4-6"

STATUSES = ["design", "dev", "uat", "prod", "done", "blocked", "cancelled"]

DEFAULT_SECTION_ORDER = ["solution", "arch", "market_demand", "sales_strategy", "revenue_model", "timeline", "learning", "impact"]

SECTION_LABELS = {
    "solution":      "solution",
    "arch":          "how it works",
    "market_demand": "market demand",
    "sales_strategy":"sales",
    "revenue_model": "revenue",
    "timeline":      "timeline",
    "learning":      "what you'll learn",
    "impact":        "impact",
}

MODELS = {
    "claude-haiku-4-5-20251001": {
        "label": "Haiku 4.5",
        "input_cost":  0.80 / 1_000_000,
        "output_cost": 4.00 / 1_000_000,
    },
    "claude-sonnet-4-6": {
        "label": "Sonnet 4.6",
        "input_cost":  3.00 / 1_000_000,
        "output_cost": 15.00 / 1_000_000,
    },
    "claude-opus-4-7": {
        "label": "Opus 4.7",
        "input_cost":  15.00 / 1_000_000,
        "output_cost": 75.00 / 1_000_000,
    },
}

SECTIONS = [
    "solution", "arch_technical", "arch_nontechnical",
    "market_demand", "sales_strategy", "revenue_model",
    "timeline", "learning", "impact",
]


def _call_claude(client: anthropic.Anthropic, problem: str, model: str = DEFAULT_MODEL) -> tuple[dict, dict]:
    model = model if model in MODELS else DEFAULT_MODEL
    pricing = MODELS[model]
    msg = client.messages.create(
        model=model,
        max_tokens=2048,
        messages=[{"role": "user", "content": PLAN_PROMPT.format(problem=problem)}],
    )
    text = msg.content[0].text.strip()
    match = re.search(r"\{.*\}", text, re.DOTALL)
    try:
        data = json.loads(match.group(0)) if match else {}
    except json.JSONDecodeError:
        data = {}
    usage = {
        "model": model,
        "input_tokens": msg.usage.input_tokens,
        "output_tokens": msg.usage.output_tokens,
        "cost_usd": round(
            msg.usage.input_tokens  * pricing["input_cost"] +
            msg.usage.output_tokens * pricing["output_cost"], 6
        ),
    }
    return data, usage


def _log(conn, report_id: int, action: str, problem: str, usage: dict) -> None:
    conn.execute(
        """INSERT INTO report_history (report_id, action, problem, model, input_tokens, output_tokens, cost_usd)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (report_id, action, problem, usage["model"], usage["input_tokens"], usage["output_tokens"], usage["cost_usd"]),
    )


def generate_plan(client: anthropic.Anthropic, conn, problem: str, model: str = DEFAULT_MODEL) -> int:
    data, usage = _call_claude(client, problem, model)
    row = conn.execute(
        """INSERT INTO reports (
               problem,
               section_summary, section_solution,
               section_arch_technical, section_arch_nontechnical,
               section_market_demand, section_sales_strategy,
               section_revenue_model, section_timeline,
               section_learning, section_impact
           ) VALUES (
               %(problem)s,
               %(summary)s, %(solution)s,
               %(arch_technical)s, %(arch_nontechnical)s,
               %(market_demand)s, %(sales_strategy)s,
               %(revenue_model)s, %(timeline)s,
               %(learning)s, %(impact)s
           ) RETURNING id""",
        {"problem": problem, "summary": "", **{k: str(data.get(k, "")) for k in SECTIONS}},
    ).fetchone()
    report_id = row["id"]
    _log(conn, report_id, "created", problem, usage)
    return report_id


def update_plan(client: anthropic.Anthropic, conn, report_id: int, problem: str, model: str = DEFAULT_MODEL) -> None:
    data, usage = _call_claude(client, problem, model)
    conn.execute(
        """UPDATE reports SET
               problem = %(problem)s,
               updated_at = now(),
               section_solution         = %(solution)s,
               section_arch_technical   = %(arch_technical)s,
               section_arch_nontechnical= %(arch_nontechnical)s,
               section_market_demand    = %(market_demand)s,
               section_sales_strategy   = %(sales_strategy)s,
               section_revenue_model    = %(revenue_model)s,
               section_timeline         = %(timeline)s,
               section_learning         = %(learning)s,
               section_impact           = %(impact)s
           WHERE id = %(id)s""",
        {"problem": problem, "id": report_id, **{k: str(data.get(k, "")) for k in SECTIONS}},
    )
    _log(conn, report_id, "updated", problem, usage)


def get_report(conn, report_id: int) -> dict | None:
    return conn.execute(
        "SELECT * FROM reports WHERE id = %s", (report_id,)
    ).fetchone()


def get_history(conn, report_id: int) -> list:
    return conn.execute(
        """SELECT action, problem, occurred_at, model, input_tokens, output_tokens, cost_usd
           FROM report_history WHERE report_id = %s ORDER BY occurred_at ASC""",
        (report_id,),
    ).fetchall()


def update_settings(conn, report_id: int, status: str, section_order: list) -> None:
    import json as _json
    conn.execute(
        "UPDATE reports SET status = %s, section_order = %s WHERE id = %s",
        (status, _json.dumps(section_order), report_id),
    )


def list_reports(conn) -> list:
    return conn.execute(
        "SELECT id, problem, created_at, section_solution, status FROM reports ORDER BY created_at DESC LIMIT 50"
    ).fetchall()
