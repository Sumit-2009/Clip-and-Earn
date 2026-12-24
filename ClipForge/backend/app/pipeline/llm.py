"""Optional AI analysis providers (user-configured; the app never requires them).

When a provider is enabled, the transcripts of the top candidate moments (only
text, never video/audio) are sent to it to re-rank them and write titles.
Providers:
  * ollama    – a local model server on this computer (no data leaves the PC)
  * anthropic – Claude via the official Anthropic SDK (cloud, needs an API key)
  * openai    – any OpenAI-compatible /chat/completions endpoint (cloud or local)
"""
from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import httpx

from .. import settings_store

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "clips": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "keep": {"type": "boolean"},
                    "overall": {"type": "integer"},
                    "hook": {"type": "integer"},
                    "context": {"type": "integer"},
                    "emotion": {"type": "integer"},
                    "info": {"type": "integer"},
                    "story": {"type": "integer"},
                    "engagement": {"type": "integer"},
                    "ending": {"type": "integer"},
                    "standalone": {"type": "integer"},
                    "reason": {"type": "string"},
                    "categories": {"type": "array", "items": {"type": "string"}},
                    "title": {"type": "string"},
                    "hook_line": {"type": "string"},
                    "shorts_title": {"type": "string"},
                    "description": {"type": "string"},
                    "hashtags": {"type": "array", "items": {"type": "string"}},
                    "caption": {"type": "string"},
                },
                "required": ["id", "keep", "overall", "hook", "context", "emotion", "info", "story", "engagement",
                             "ending", "standalone", "reason", "categories", "title", "hook_line", "shorts_title",
                             "description", "hashtags", "caption"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["clips"],
    "additionalProperties": False,
}

SYSTEM = """You are an experienced short-form video editor reviewing candidate clips cut from a longer video.
For each candidate you get its id, duration and the exact transcript of the segment (plus signals the
local analyzer measured, such as loud reactions). Judge each one as a standalone vertical short.

Score 0-100 (integers) on: hook (do the first seconds grab attention), context (does it start and end at
natural boundaries, no missing setup), emotion, info (information value), story, engagement (would viewers
comment/share), ending (clean, satisfying end), standalone (understandable with no prior context), and
overall. Be critical and calibrated: an average clip is ~50; reserve 85+ for genuinely strong moments.
Set keep=false for clips that are confusing, repetitive, filler, or start/end mid-thought.

Write a one-sentence reason grounded in what is actually said. Write metadata in the transcript's language:
title (max 60 chars, no clickbait that misrepresents the content), hook_line (an on-screen opening line),
shorts_title (max 100 chars), description (1-2 sentences), 3-6 hashtags (with #), and a social caption.
Only describe what the transcript supports; never invent events. Categories are short labels like funny,
story, insight, opinion, emotional, reaction, rage, clutch, fail, win, jumpscare."""


class LLMError(RuntimeError):
    pass


def enabled() -> bool:
    return settings_store.load()["ai"]["provider"] in ("ollama", "anthropic", "openai")


def describe() -> dict:
    ai = settings_store.load()["ai"]
    p = ai["provider"]
    if p == "ollama":
        return {"provider": p, "model": ai["ollama_model"], "local": True}
    if p == "anthropic":
        return {"provider": p, "model": ai["anthropic_model"], "local": False}
    if p == "openai":
        return {"provider": p, "model": ai["openai_model"], "local": ai["openai_base_url"].startswith(
            ("http://127.0.0.1", "http://localhost"))}
    return {"provider": "none", "model": None, "local": True}


def _prompt(items: list[dict], context: dict) -> str:
    head = (f"Video: {context.get('name', '')}\nContent style: {context.get('style', 'general')}"
            f"{' (gaming livestream — reactions to gameplay matter even with little speech)' if context.get('gaming') else ''}\n"
            f"Preferred moments: {', '.join(context.get('preferred') or []) or 'any'}\n\nCandidates:\n")
    body = "\n\n".join(
        f"[id={it['id']}] {it['duration']:.0f}s, local signals: {it['signals']}\nTranscript: {it['text'] or '(no speech)'}"
        for it in items)
    return head + body + "\n\nReturn JSON with one entry per candidate id."


def _anthropic(prompt: str, ai: dict) -> dict:
    import anthropic
    if not ai.get("anthropic_api_key"):
        raise LLMError("Anthropic API key is not set (Settings → AI analysis).")
    client = anthropic.Anthropic(api_key=ai["anthropic_api_key"], timeout=180, max_retries=2)
    params: dict[str, Any] = dict(
        model=ai.get("anthropic_model") or "claude-opus-5-5",
        max_tokens=16000,
        system=SYSTEM,
        messages=[{"role": "user", "content": prompt}],
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
    )
    try:
        # Server-side refusal fallback: if the model declines, the API reroutes automatically.
        resp = client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **params)
    except anthropic.BadRequestError:
        resp = client.messages.create(**params)
    except anthropic.AuthenticationError as e:
        raise LLMError("Anthropic rejected the API key.") from e
    except anthropic.RateLimitError as e:
        raise LLMError("Anthropic rate limit reached — try again later.") from e
    except anthropic.APIConnectionError as e:
        raise LLMError(f"Could not reach the Anthropic API: {e}") from e
    except anthropic.APIStatusError as e:
        raise LLMError(f"Anthropic API error {e.status_code}: {e.message}") from e
    if resp.stop_reason == "refusal":
        raise LLMError("The model declined to analyse this content.")
    text = next((b.text for b in resp.content if getattr(b, "type", "") == "text"), "")
    return json.loads(text)


def _ollama(prompt: str, ai: dict) -> dict:
    url = ai["ollama_url"].rstrip("/") + "/api/chat"
    try:
        r = httpx.post(url, timeout=600, json={
            "model": ai["ollama_model"], "stream": False, "format": SCHEMA,
            "options": {"temperature": 0.2},
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]})
    except httpx.HTTPError as e:
        raise LLMError(f"Could not reach Ollama at {ai['ollama_url']}: {e}") from e
    if r.status_code != 200:
        raise LLMError(f"Ollama error {r.status_code}: {r.text[:300]}")
    return json.loads(r.json()["message"]["content"])


def _openai(prompt: str, ai: dict) -> dict:
    url = ai["openai_base_url"].rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {ai['openai_api_key']}"} if ai.get("openai_api_key") else {}
    try:
        r = httpx.post(url, headers=headers, timeout=300, json={
            "model": ai["openai_model"],
            "response_format": {"type": "json_schema", "json_schema": {"name": "clips", "schema": SCHEMA,
                                                                       "strict": True}},
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]})
    except httpx.HTTPError as e:
        raise LLMError(f"Could not reach {ai['openai_base_url']}: {e}") from e
    if r.status_code != 200:
        raise LLMError(f"API error {r.status_code}: {r.text[:300]}")
    return json.loads(r.json()["choices"][0]["message"]["content"])


def review(items: list[dict], context: dict, log: Callable[[str], None] = print,
           on_batch: Callable[[int, int], None] | None = None) -> dict[str, dict]:
    """Return {candidate_id: review} for the given candidates (batched)."""
    ai = settings_store.load()["ai"]
    fn = {"anthropic": _anthropic, "ollama": _ollama, "openai": _openai}.get(ai["provider"])
    if fn is None:
        return {}
    out: dict[str, dict] = {}
    batch = 8
    total = (len(items) + batch - 1) // batch
    for b in range(total):
        chunk = items[b * batch:(b + 1) * batch]
        data = fn(_prompt(chunk, context), ai)
        for c in data.get("clips", []):
            if isinstance(c, dict) and c.get("id"):
                out[str(c["id"])] = c
        if on_batch:
            on_batch(b + 1, total)
    log(f"AI review ({ai['provider']}) returned {len(out)}/{len(items)} candidates")
    return out


def test_connection() -> dict:
    ai = settings_store.load()["ai"]
    item = [{"id": "t1", "duration": 20, "signals": "none",
             "text": "Here's the thing nobody tells you about learning to code: the first month is the hardest."}]
    try:
        res = review(item, {"name": "Connection test", "style": "general"})
        return {"ok": bool(res), "provider": ai["provider"], "sample": res.get("t1")}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "provider": ai["provider"], "error": str(e)}
