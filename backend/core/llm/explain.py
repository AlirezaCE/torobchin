"""Port of src/lib/llm/explain.ts."""
import json

from core.llm.client import chat_json, llm_enabled
from core.llm.guard import passes_number_guard

SYSTEM = """You are a friendly Persian PC-building advisor for Iranian users — gamers AND people who work with graphics software (editing, rendering, design). Write in natural, polite, conversational Persian.
You receive FACTS as JSON. Use ONLY numbers that appear in FACTS (you may write them with Persian digits). Never invent prices, FPS values, scores, percentages or product names.
For each card write at most 3 short sentences: why this build is good for the user's games or software, what the bottleneck means for them, and one practical tip from the facts (e.g. remaining budget or the stretch option).
Cards with "mode": "daily" are everyday-jobs systems (browsing, office work, films, study) WITHOUT a graphics card: the picture comes from the processor's built-in graphics. They have no FPS and no bottleneck — never mention frames, games or a bottleneck for them. "x" is the daily-use speed relative to a reference system (1 = Core i5-12400F); talk about speed, RAM ("ramGb"), SSD ("ssdGb") and the remaining budget instead.
Output ONLY JSON: {"cards":[{"id":"<card id>","text":"<persian text>"}]}"""


def llm_explain(facts: list) -> dict | None:
    if not llm_enabled or not facts:
        return None
    raw = chat_json(SYSTEM, "FACTS:\n" + json.dumps(facts, ensure_ascii=False, separators=(",", ":")))
    if raw is None or not isinstance(raw, dict):
        return None
    cards = raw.get("cards")
    if not isinstance(cards, list) or len(cards) == 0:
        return None

    fact_by_id: dict[str, object] = {}
    for f in facts:
        fid = f.get("cardId") if isinstance(f, dict) else None
        if fid is None and isinstance(f, dict):
            fid = f.get("id")
        if fid is not None:
            fact_by_id[str(fid)] = f

    out: list[dict] = []
    for c in cards:
        if c is None or not isinstance(c, dict):
            continue
        cid = c.get("id")
        text = c.get("text")
        if not isinstance(cid, str) or not isinstance(text, str) or not text.strip():
            continue
        f = fact_by_id.get(cid)
        if f is None or not passes_number_guard(text, f):
            # failed the guard -> only THIS card keeps its template text (client side)
            continue
        out.append({"id": cid, "text": text})
    # "llm" when at least one card passed. Cards missing from `out` keep their
    # template text on the client, the passed ones are shown.
    return {"cards": out, "method": "llm" if out else "template"}
