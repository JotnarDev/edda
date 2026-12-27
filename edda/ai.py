"""AI: one small client for Gemini or any OpenAI-compatible API, and the artist summaries."""
import re
import time

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import config
from .musicbrainz import mb_artist
from .paths import artist_dir
from .wiki import wikidata, wikipedia_intro

router = APIRouter()


def ai_enabled() -> bool:
    return config.AI_PROVIDER in ("gemini", "openai")


def _gemini(prompt: str, as_json: bool) -> httpx.Response:
    return httpx.post(f"https://generativelanguage.googleapis.com/v1beta/models/{config.AI_MODEL}:generateContent",
                      headers={"x-goog-api-key": config.AI_KEY, "Content-Type": "application/json"},
                      json={"contents": [{"parts": [{"text": prompt}]}],
                            "generationConfig": {"temperature": 0.4, **({"responseMimeType": "application/json"} if as_json else {})}},
                      timeout=120)


def _openai(prompt: str, as_json: bool) -> httpx.Response:
    """Any OpenAI-compatible chat API: OpenAI, OpenRouter, Ollama (http://host:11434/v1), LM Studio..."""
    headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {config.AI_KEY}"} if config.AI_KEY else {})}
    body = {"model": config.AI_MODEL, "temperature": 0.4, "messages": [{"role": "user", "content": prompt}],
            **({"response_format": {"type": "json_object"}} if as_json else {})}
    return httpx.post(f"{config.AI_BASE_URL}/chat/completions", headers=headers, json=body, timeout=300)


def _text(r: httpx.Response) -> str:
    data = r.json()
    if config.AI_PROVIDER == "gemini":
        return " ".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"]).strip()
    return (data["choices"][0]["message"]["content"] or "").strip()


def ask_ai(prompt: str, as_json: bool = False) -> str:
    """One prompt to the configured AI. Retries the free tiers' "too many requests" a couple of times."""
    if not ai_enabled():
        raise HTTPException(503, "no AI configured: set EDDA_AI_PROVIDER (or GEMINI_API_KEY) and restart Edda")
    call = _gemini if config.AI_PROVIDER == "gemini" else _openai
    for attempt in range(3):
        try:
            r = call(prompt, as_json)
        except httpx.HTTPError as e:
            raise HTTPException(502, f"the AI did not answer ({type(e).__name__})") from None
        if r.status_code in (429, 503) and attempt < 2:  # free tiers: a few requests per minute
            time.sleep(20 * (attempt + 1))
            continue
        if r.status_code != 200:
            if r.status_code == 429:
                raise HTTPException(429, "AI rate limit reached, try again later")
            raise HTTPException(502, f"the AI answered {r.status_code}")
        try:
            return _text(r)
        except (KeyError, IndexError, TypeError, ValueError):
            raise HTTPException(502, "the AI gave no text") from None
    raise HTTPException(503, "the AI is busy (rate limit), try again in a minute")


def ai_summary_for(name: str, mbid: str = "") -> dict:
    facts, intro = {}, ""
    try:
        facts = mb_artist(name, mbid)
        intro = wikipedia_intro(wikidata(facts.get("qid", "")))
    except HTTPException:
        pass
    known = "; ".join(f"{k}: {facts[k]}" for k in ("type", "country", "started", "ended", "genre") if facts.get(k))
    prompt = (f"Write a summary of the music artist {name} in about 50 words, in English.\n"
              "Write it for the artist page of a music player: plain text, one paragraph, no title, no markdown, "
              "no quotes around it. Use only facts from the notes below or that you are sure about; if you are not "
              "sure of something, leave it out rather than guess.\n"
              f"MusicBrainz: {known or 'nothing'}\nWikipedia: {intro or 'nothing'}")
    text = re.sub(r"\s+", " ", ask_ai(prompt).replace("**", "").replace("__", "")).strip().strip('"')
    return {"summary": text, "grounded": bool(intro), "model": config.AI_MODEL}


class NameRequest(BaseModel):
    name: str
    mbid: str = ""


@router.post("/api/artist/ai-summary")
def artist_ai_summary(req: NameRequest):
    """A ~50-word summary written by the AI from MusicBrainz + Wikipedia. Not saved: it fills the form."""
    artist_dir(req.name)
    return ai_summary_for(req.name, req.mbid)
