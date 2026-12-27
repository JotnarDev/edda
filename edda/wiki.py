"""Wikidata, Wikipedia and Wikimedia Commons lookups."""
from urllib.parse import quote

import httpx

from .config import UA


def commons_url(filename: str, width: int) -> str:
    return f"https://commons.wikimedia.org/wiki/Special:FilePath/{quote(filename.replace(' ', '_'))}?width={width}"


def wikidata(qid: str) -> dict:
    if not qid:
        return {}
    try:
        wd = httpx.get(f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json", headers={"User-Agent": UA}, timeout=20).json()
        return wd.get("entities", {}).get(qid, {})
    except (httpx.HTTPError, ValueError):
        return {}


def wikipedia_intro(entity: dict) -> str:
    title = (entity.get("sitelinks", {}).get("enwiki") or {}).get("title")
    if not title:
        return ""
    try:
        r = httpx.get(f"https://en.wikipedia.org/api/rest_v1/page/summary/{quote(title.replace(' ', '_'))}",
                      headers={"User-Agent": UA}, timeout=20)
        return r.json().get("extract", "") if r.status_code == 200 else ""
    except (httpx.HTTPError, ValueError):
        return ""
