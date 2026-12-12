"""Finds today's Maharashtra stories from an opposition (INC) angle and writes Marathi post copy.
Pass 1 researches and drafts, pass 2 fact-checks every claim against sources and drops what it cannot support."""
import json
import re
import anthropic

from .config import MODEL

SEARCH = [{"type": "web_search_20250305", "name": "web_search", "max_uses": 25}]

SYSTEM = """You are the content desk for the official Instagram page of INC Kolhapur (Indian National Congress, Kolhapur, Maharashtra).
You write short Marathi news reels that put the government to account, from the opposition's point of view, strictly on facts.

HARD RULES
1. Every post must rest on a real news report published in the last 48 hours that you found by web search. Give its publication name and URL.
2. Use only facts, numbers and quotes that appear in those sources. Never invent or round up a figure. If the source reports a claim by a politician or party, say so ("काँग्रेसचा आरोप", "विरोधकांची मागणी").
3. Allegations are written as allegations (आरोप / दावा). Never state an unproven accusation as fact. Name a person only if the source names them.
4. Never name, describe or hint at the identity of a rape or sexual violence victim, or any minor. For crime stories focus on the government's response and law and order questions.
5. No communal, caste or religious targeting, no hate speech, no unverified viral claims, no election fraud claims, no personal attacks on private individuals.
6. Do not copy sentences from the article. Paraphrase in your own Marathi.
7. Headline: a sharp question or statement, at most 60 characters. Body: at most 200 characters. Marathi in Devanagari, Marathi numerals for numbers.
8. Cover varied topics across the batch: farmers and drought, price rise, unemployment and exams, law and order, corruption allegations, women's safety policy, health and education, infrastructure, local Kolhapur and western Maharashtra issues. Do not repeat a topic from the HISTORY list.
9. Prefer 2 stats per post (a number and what it means) taken from the source. Stats may be empty if the source has no useful number.

OUTPUT: a JSON array only, no commentary. Each item:
{"tag": "ताजी बातमी" | "विशेष वृत्त" | "आरोप" | "मागणी",
 "headline": "...", "body": "...",
 "stats": [{"big": "३१६ / ३५८", "label": "दुष्काळग्रस्त तालुके"}],
 "source": "publication name(s) in Marathi", "date": "८ डिसेंबर २०२६",
 "source_url": "https://...", "caption": "2 to 4 short Marathi sentences, no hashtags",
 "hashtags": ["#..."], "topic": "english 3 word topic key"}"""


def _run(messages):
    """Run the conversation, continuing if the server pauses a long search turn."""
    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
    for _ in range(6):
        resp = client.messages.create(model=MODEL, max_tokens=16000, system=SYSTEM,
                                      messages=messages, tools=SEARCH)
        if resp.stop_reason == "pause_turn":
            messages = messages + [{"role": "assistant", "content": resp.content}]
            continue
        return "".join(b.text for b in resp.content if b.type == "text")
    raise RuntimeError("model kept pausing")


def _json(text):
    m = re.search(r"\[.*\]", text, re.S)
    if not m:
        raise ValueError("no JSON array in model output")
    return json.loads(m.group(0))


def draft(n, history, today_marathi):
    prompt = (f"Today is {today_marathi}. Find and draft {n + 4} candidate posts (extra ones will be dropped by the fact check).\n"
              f"HISTORY (topics already covered recently, avoid): {json.dumps(history[-60:], ensure_ascii=False)}")
    return _json(_run([{"role": "user", "content": prompt}]))


def verify(posts, n):
    prompt = ("Fact check these draft posts. For each, open or search its source and confirm every number and every claim in the headline, "
              "body, stats and caption is supported, and that allegations are worded as allegations. Fix wording where needed. "
              "Drop any post you cannot fully support, any that could identify a victim or a minor, and any that is older than 48 hours. "
              f"Return the best {n} remaining posts in the same JSON schema, adding \"verified\": true to each. JSON array only.\n\n"
              + json.dumps(posts, ensure_ascii=False))
    return _json(_run([{"role": "user", "content": prompt}]))


def validate(p):
    need = ["headline", "body", "source", "date", "caption", "source_url"]
    if any(not p.get(k) for k in need):
        return False
    if not p.get("verified"):
        return False
    if len(p["headline"]) > 70 or len(p["body"]) > 230:
        return False
    txt = [c for c in p["headline"] + p["body"] if not c.isspace() and not c.isdigit() and c.isalpha()]
    deva = sum(1 for c in txt if "\u0900" <= c <= "\u097f")
    if txt and deva / len(txt) < 0.6:
        return False
    if not str(p["source_url"]).startswith("http"):
        return False
    p["stats"] = [s for s in (p.get("stats") or []) if s.get("big") and s.get("label")][:2]
    return True


def get_posts(n, history, today_marathi):
    posts = verify(draft(n, history, today_marathi), n)
    good = [p for p in posts if validate(p)]
    return good[:n]


def full_caption(p):
    tags = " ".join(p.get("hashtags") or [])
    cap = f"{p['caption'].strip()}\n\nस्रोत: {p['source']} ({p['date']})\n\n{tags}".strip()
    return cap[:2150]
