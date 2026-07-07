"""Unit-Tests: ``llm_complete``-Verzweigung (engine/llm.py).

Beweist je Provider (anthropic / azure_openai / azure_ai_inference), dass
``llm_complete`` in den richtigen Zweig dispatcht -- OHNE echten Netzcall und
OHNE echten Key. Zusaetzlich Transport-Details (Endpoint/Header) und der
429-Backoff werden mit gepatchtem Transport geprueft.
"""
import json
import sys
import types
import urllib.error

import pytest

import engine.llm as llm


# --------------------------------------------------------------------------- #
# Dispatch: llm_complete waehlt anhand cfg['ai_provider'] den richtigen Zweig.
# --------------------------------------------------------------------------- #
def test_dispatch_anthropic_default(monkeypatch):
    """Ohne ai_provider -> Default 'anthropic' -> call_claude."""
    calls = {}

    def fake_claude(api_key, model, system, user_msg, max_tokens=1200, timeout=90):
        calls["claude"] = {"api_key": api_key, "model": model}
        return "CLAUDE_OK"

    monkeypatch.setattr(llm, "call_claude", fake_claude)
    # Andere Zweige duerfen NICHT laufen:
    monkeypatch.setattr(llm, "call_azure_openai",
                        lambda *a, **k: pytest.fail("falscher Zweig: azure_openai"))
    monkeypatch.setattr(llm, "call_azure_ai_inference",
                        lambda *a, **k: pytest.fail("falscher Zweig: azure_ai"))

    out = llm.llm_complete({"anthropic_api_key": "k", "model": "claude-x"},
                           "sys", "user")
    assert out == "CLAUDE_OK"
    assert calls["claude"] == {"api_key": "k", "model": "claude-x"}


def test_dispatch_azure_openai(monkeypatch):
    monkeypatch.setattr(llm, "call_azure_openai",
                        lambda cfg, system, user_msg, max_tokens=1200, timeout=90: "AOAI_OK")
    monkeypatch.setattr(llm, "call_claude",
                        lambda *a, **k: pytest.fail("falscher Zweig: anthropic"))
    monkeypatch.setattr(llm, "call_azure_ai_inference",
                        lambda *a, **k: pytest.fail("falscher Zweig: azure_ai"))
    out = llm.llm_complete({"ai_provider": "azure_openai"}, "sys", "user")
    assert out == "AOAI_OK"


def test_dispatch_azure_ai_inference(monkeypatch):
    monkeypatch.setattr(llm, "call_azure_ai_inference",
                        lambda cfg, system, user_msg, max_tokens=1200, timeout=90: "FOUNDRY_OK")
    monkeypatch.setattr(llm, "call_claude",
                        lambda *a, **k: pytest.fail("falscher Zweig: anthropic"))
    monkeypatch.setattr(llm, "call_azure_openai",
                        lambda *a, **k: pytest.fail("falscher Zweig: azure_openai"))
    # Case-insensitive + Whitespace-tolerant laut Implementierung.
    out = llm.llm_complete({"ai_provider": "  Azure_AI_Inference "}, "sys", "user")
    assert out == "FOUNDRY_OK"


def test_dispatch_unknown_provider_falls_back_to_anthropic(monkeypatch):
    monkeypatch.setattr(llm, "call_claude",
                        lambda *a, **k: "FALLBACK_CLAUDE")
    out = llm.llm_complete({"ai_provider": "does-not-exist"}, "sys", "user")
    assert out == "FALLBACK_CLAUDE"


# --------------------------------------------------------------------------- #
# Transport-Helfer: faked urllib.urlopen (Context-Manager-faehig).
# --------------------------------------------------------------------------- #
class _FakeResp:
    def __init__(self, payload):
        self._b = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_call_claude_transport(monkeypatch):
    """anthropic-Zweig: richtiger Endpoint + Header (x-api-key, version), Text."""
    seen = {}

    def fake_urlopen(req, timeout=90):
        seen["url"] = req.full_url
        seen["headers"] = {k.lower(): v for k, v in req.header_items()}
        seen["body"] = json.loads(req.data.decode("utf-8"))
        return _FakeResp({"content": [{"type": "text", "text": "Hallo Welt"}]})

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_urlopen)
    out = llm.call_claude("test-key", "claude-sonnet-4-6", "SYS", "USER")
    assert out == "Hallo Welt"
    assert seen["url"] == llm.ANTHROPIC_URL
    assert seen["headers"]["x-api-key"] == "test-key"
    assert seen["headers"]["anthropic-version"] == llm.ANTHROPIC_VERSION
    assert seen["body"]["system"] == "SYS"
    assert seen["body"]["messages"][0]["content"] == "USER"


def test_call_claude_429_backoff_then_success(monkeypatch):
    """429 wird mit Backoff erneut versucht (time.sleep gepatcht -> kein Warten)."""
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    state = {"n": 0}

    def fake_urlopen(req, timeout=90):
        if state["n"] == 0:
            state["n"] += 1
            raise urllib.error.HTTPError(req.full_url, 429, "Too Many", {}, None)
        return _FakeResp({"content": [{"type": "text", "text": "spaeter ok"}]})

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_urlopen)
    out = llm.call_claude("k", "m", "s", "u")
    assert out == "spaeter ok"
    assert state["n"] == 1   # genau ein Retry


def test_call_claude_non_429_raises(monkeypatch):
    def fake_urlopen(req, timeout=90):
        raise urllib.error.HTTPError(req.full_url, 500, "Server", {}, None)
    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(urllib.error.HTTPError):
        llm.call_claude("k", "m", "s", "u")


def test_call_azure_openai_transport(monkeypatch):
    """azure_openai-Zweig: URL enthaelt Deployment+API-Version, api-key-Header."""
    seen = {}

    def fake_urlopen(req, timeout=90):
        seen["url"] = req.full_url
        seen["headers"] = {k.lower(): v for k, v in req.header_items()}
        return _FakeResp({"choices": [{"message": {"content": "AOAI-Text"}}]})

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_urlopen)
    cfg = {"azure_openai_endpoint": "https://eu.openai.azure.com/",
           "azure_openai_deployment": "gpt-eu",
           "azure_openai_key": "aoai-key"}
    out = llm.call_azure_openai(cfg, "SYS", "USER")
    assert out == "AOAI-Text"
    assert "deployments/gpt-eu/chat/completions" in seen["url"]
    assert "api-version=" in seen["url"]
    assert seen["headers"]["api-key"] == "aoai-key"


def test_call_azure_openai_unconfigured_raises():
    """Fehlt Konfiguration -> klare RuntimeError (kein stiller Netzcall)."""
    with pytest.raises(RuntimeError):
        llm.call_azure_openai({}, "SYS", "USER")


def test_call_azure_ai_inference_sdk_path(monkeypatch):
    """azure_ai_inference-Zweig: routet ueber das openai-SDK (gefakt).

    Entra-Token-Provider wird auf None gezwungen -> Key-Fallback (hermetisch).
    Ein Fake-OpenAI-Client liefert den Inhalt zurueck -> kein Netz.
    """
    monkeypatch.setattr(llm, "_azure_ai_token_provider", lambda *_a: None)

    captured = {}

    class _FakeChoice:
        def __init__(self, content):
            self.message = types.SimpleNamespace(content=content)

    class _FakeCompletions:
        def create(self, model, messages, max_tokens):
            captured["model"] = model
            captured["messages"] = messages
            return types.SimpleNamespace(choices=[_FakeChoice("Foundry-Antwort")])

    class _FakeOpenAI:
        def __init__(self, base_url, api_key, timeout):
            captured["base_url"] = base_url
            captured["api_key"] = api_key
            self.chat = types.SimpleNamespace(completions=_FakeCompletions())

    fake_mod = types.ModuleType("openai")
    fake_mod.OpenAI = _FakeOpenAI
    monkeypatch.setitem(sys.modules, "openai", fake_mod)

    cfg = {"azure_ai_base_url": "https://foundry.eu/openai/v1/",
           "azure_ai_deployment": "Mistral-Large-3",
           "azure_ai_key": "foundry-key"}
    out = llm.call_azure_ai_inference(cfg, "SYS", "USER")
    assert out == "Foundry-Antwort"
    assert captured["model"] == "Mistral-Large-3"
    assert captured["base_url"] == "https://foundry.eu/openai/v1/"
    assert captured["messages"][0]["role"] == "system"


def test_call_azure_ai_inference_requires_base_url(monkeypatch):
    monkeypatch.setattr(llm, "_azure_ai_token_provider", lambda *_a: None)
    with pytest.raises(RuntimeError):
        llm.call_azure_ai_inference({"azure_ai_key": "k"}, "SYS", "USER")
