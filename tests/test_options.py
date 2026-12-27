"""Optional parts: AI providers, translation language, Skald integration, external lyrics job, /api/config."""
import json

import pytest

from conftest import MUSIC
from edda import config, lyrics

ONE = "Artist A/Album One"
MP3_1 = f"{ONE}/01 - First.mp3"
LRC_1 = MUSIC / ONE / "01 - First.lrc"
SYNCED = "[00:01.00]Hello\n[00:02.50]World\n"
OLLAMA = "http://ollama:11434/v1/chat/completions"


@pytest.fixture
def openai_compatible(monkeypatch):
    monkeypatch.setattr(config, "AI_PROVIDER", "openai")
    monkeypatch.setattr(config, "AI_BASE_URL", "http://ollama:11434/v1")
    monkeypatch.setattr(config, "AI_MODEL", "llama3.1")
    monkeypatch.setattr(config, "AI_KEY", "")


def chat_answer(text: str) -> dict:
    return {"choices": [{"message": {"role": "assistant", "content": text}}]}


def test_config_tells_the_ui_what_is_on(client):
    c = client.get("/api/config").json()
    assert c["ai"] is True and c["aiProvider"] == "gemini" and c["aiModel"] == "test-model"
    assert c["translateTo"] == "es" and c["translateFile"] == "es" and c["skald"] is True


def test_openai_compatible_translation(client, no_network, openai_compatible):
    LRC_1.write_text(SYNCED)
    route = no_network.post(OLLAMA).respond(200, json=chat_answer(json.dumps({"lines": ["Hola", "Mundo"]})))
    r = client.post("/api/translation", json={"file": MP3_1, "ai": True})
    assert r.status_code == 200, r.text
    sent = json.loads(route.calls.last.request.content)
    assert sent["model"] == "llama3.1" and sent["response_format"] == {"type": "json_object"}
    assert "Authorization" not in route.calls.last.request.headers  # local Ollama needs no key
    assert (MUSIC / ONE / "01 - First.es.lrc").read_text().endswith("[00:01.00]Hola\n[00:02.50]Mundo\n")


def test_openai_compatible_sends_the_key(client, no_network, openai_compatible, monkeypatch):
    monkeypatch.setattr(config, "AI_KEY", "sk-test")
    route = no_network.post(OLLAMA).respond(200, json=chat_answer("A band from somewhere."))
    no_network.get(url__regex=r"musicbrainz\.org").respond(503)
    r = client.post("/api/artist/ai-summary", json={"name": "Artist A"})
    assert r.status_code == 200, r.text
    assert r.json()["summary"] == "A band from somewhere." and r.json()["model"] == "llama3.1"
    assert route.calls.last.request.headers["Authorization"] == "Bearer sk-test"


def test_no_ai_configured(client, monkeypatch):
    monkeypatch.setattr(config, "AI_PROVIDER", "none")
    LRC_1.write_text(SYNCED)
    r = client.post("/api/translation", json={"file": MP3_1, "ai": True})
    assert r.status_code == 503 and "EDDA_AI_PROVIDER" in r.json()["detail"]
    assert client.get("/api/config").json()["ai"] is False
    assert client.get("/api/artists/autofill").json()["ai"] is False


def test_translation_into_another_language(client, no_network, monkeypatch):
    monkeypatch.setattr(config, "TRANSLATE_TO", "pt-BR")
    LRC_1.write_text(SYNCED)
    route = no_network.post(url__regex=r"googleapis").respond(
        200, json={"candidates": [{"content": {"parts": [{"text": '{"lines": ["Olá", "Mundo"]}'}]}}]})
    r = client.post("/api/translation", json={"file": MP3_1, "ai": True})
    assert r.status_code == 200, r.text
    assert "Brazilian Portuguese" in json.loads(route.calls.last.request.content)["contents"][0]["parts"][0]["text"]
    pt = MUSIC / ONE / "01 - First.pt.lrc"
    assert pt.read_text() == "[re:Music Tags translation pt]\n[00:01.00]Olá\n[00:02.50]Mundo\n"
    assert r.json()["lang"] == "pt"
    assert client.get("/api/album", params={"path": ONE}).json()["tracks"][0]["tr"] is True


def test_already_in_the_target_language(client, no_network, monkeypatch):
    monkeypatch.setattr(config, "TRANSLATE_TO", "de")
    LRC_1.write_text(SYNCED)
    no_network.post(url__regex=r"googleapis").respond(
        200, json={"candidates": [{"content": {"parts": [{"text": '{"same": true}'}]}}]})
    assert client.post("/api/translation", json={"file": MP3_1, "ai": True}).json()["same"] is True
    assert "already in German" in (MUSIC / ONE / "01 - First.de.lrc").read_text()


def test_translations_off(client, monkeypatch):
    monkeypatch.setattr(config, "TRANSLATE_TO", "")
    assert client.get("/api/translation", params={"file": MP3_1}).status_code == 404
    assert client.post("/api/translation/album", json={"album": ONE}).status_code == 404
    assert "tr" not in lyrics.lyric_files(MUSIC / MP3_1)
    assert client.get("/api/album", params={"path": ONE}).json()["tracks"][0]["tr"] is False


def test_removing_lyrics_keeps_a_translation_when_translations_are_off(client, monkeypatch):
    monkeypatch.setattr(config, "TRANSLATE_TO", "")
    LRC_1.write_text(SYNCED)
    es = MUSIC / ONE / "01 - First.es.lrc"
    es.write_text("[00:01.00]Hola\n")
    client.post("/api/lyrics", json={"file": MP3_1, "remove": True})
    assert not LRC_1.exists() and es.exists()


def test_skald_off(client, monkeypatch):
    monkeypatch.setattr(config, "SKALD", False)
    for path in ("/api/skald/artist", "/api/skald/discography", "/api/skald/translation"):
        assert client.get(path, params={"name": "Artist A"}).status_code == 404


def test_no_lyrics_job_configured(client, monkeypatch):
    monkeypatch.setattr(config, "LYRICS_JOB_CACHE", None)
    assert lyrics.job_status() == {}
    assert client.get("/api/lyrics", params={"file": MP3_1}).json()["job"] is None
