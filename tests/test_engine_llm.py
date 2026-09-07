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
                        lambda cfg, system, user_msg, max_tokens=1200, timeout=90, **kw: "AOAI_OK")
    monkeypatch.setattr(llm, "call_claude",
                        lambda *a, **k: pytest.fail("falscher Zweig: anthropic"))
    monkeypatch.setattr(llm, "call_azure_ai_inference",
                        lambda *a, **k: pytest.fail("falscher Zweig: azure_ai"))
    out = llm.llm_complete({"ai_provider": "azure_openai"}, "sys", "user")
    assert out == "AOAI_OK"


def test_dispatch_azure_ai_inference(monkeypatch):
    monkeypatch.setattr(llm, "call_azure_ai_inference",
                        lambda cfg, system, user_msg, max_tokens=1200, timeout=90, **kw: "FOUNDRY_OK")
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


def test_dispatch_bedrock(monkeypatch):
    """AI_PROVIDER=bedrock -> call_bedrock, NICHT die anderen Zweige."""
    monkeypatch.setattr(
        llm, "call_bedrock",
        lambda cfg, system, user_msg, max_tokens=1200, timeout=90, **kw: "BEDROCK_OK")
    monkeypatch.setattr(llm, "call_claude",
                        lambda *a, **k: pytest.fail("falscher Zweig: anthropic"))
    monkeypatch.setattr(llm, "call_azure_ai_inference",
                        lambda *a, **k: pytest.fail("falscher Zweig: azure_ai"))
    monkeypatch.setattr(llm, "call_azure_openai",
                        lambda *a, **k: pytest.fail("falscher Zweig: azure_openai"))
    out = llm.llm_complete({"ai_provider": "  Bedrock "}, "sys", "user")
    assert out == "BEDROCK_OK"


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


# --------------------------------------------------------------------------- #
# Amazon Bedrock (Converse-REST, Bearer-API-Key)
# --------------------------------------------------------------------------- #
def test_call_bedrock_transport(monkeypatch):
    """bedrock-Zweig: EU-Region+Modell in der URL, Authorization: Bearer,
    Converse-Body (system separat, user als content-Block), Text aus output."""
    seen = {}

    def fake_urlopen(req, timeout=90):
        seen["url"] = req.full_url
        seen["headers"] = {k.lower(): v for k, v in req.header_items()}
        seen["body"] = json.loads(req.data.decode("utf-8"))
        return _FakeResp({"output": {"message": {"role": "assistant",
                          "content": [{"text": "Bedrock Hallo"}]}}})

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_urlopen)
    cfg = {"bedrock_api_key": "bedrock-token", "bedrock_region": "eu-central-1",
           "bedrock_model_id": "eu.anthropic.claude-sonnet-5"}
    out = llm.call_bedrock(cfg, "SYS", "USER")
    assert out == "Bedrock Hallo"
    assert seen["url"] == ("https://bedrock-runtime.eu-central-1.amazonaws.com"
                           "/model/eu.anthropic.claude-sonnet-5/converse")
    # Authorization ist ein Bearer-Token (kein x-api-key, kein SigV4).
    assert seen["headers"]["authorization"] == "Bearer bedrock-token"
    # Converse-Format: system getrennt vom user-Turn (Injection-Haertung).
    assert seen["body"]["system"] == [{"text": "SYS"}]
    assert seen["body"]["messages"][0]["content"] == [{"text": "USER"}]
    assert seen["body"]["inferenceConfig"]["maxTokens"] == 1200


def test_call_bedrock_default_region(monkeypatch):
    """Ohne bedrock_region -> EU-Default (Frankfurt) im Endpunkt."""
    seen = {}

    def fake_urlopen(req, timeout=90):
        seen["url"] = req.full_url
        return _FakeResp({"output": {"message": {"content": [{"text": "ok"}]}}})

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_urlopen)
    llm.call_bedrock({"bedrock_api_key": "k", "bedrock_model_id": "eu.anthropic.claude-sonnet-5"}, "S", "U")
    assert f"bedrock-runtime.{llm.BEDROCK_DEFAULT_REGION}.amazonaws.com" in seen["url"]
    assert llm.BEDROCK_DEFAULT_REGION.startswith("eu-")   # DSGVO-Default


def test_call_bedrock_requires_key_and_model():
    with pytest.raises(RuntimeError):
        llm.call_bedrock({"bedrock_model_id": "eu.anthropic.claude-sonnet-5"}, "S", "U")   # kein Key
    with pytest.raises(RuntimeError):
        llm.call_bedrock({"bedrock_api_key": "k"}, "S", "U")    # kein Modell


def test_call_bedrock_rejects_non_eu_model(monkeypatch):
    """EU-Datenresidenz (Regel ohne Ausnahme): 'global.'/'us.'/'apac.'-Profile
    werden fail-closed abgelehnt -- OHNE einen Netz-Call abzusetzen."""
    monkeypatch.setattr(
        llm.urllib.request, "urlopen",
        lambda *a, **k: pytest.fail("Nicht-EU-Modell darf keinen Call ausloesen"))
    for bad in ("global.anthropic.claude-sonnet-5",
                "us.anthropic.claude-sonnet-5",
                "apac.anthropic.claude-sonnet-5",
                "anthropic.claude-sonnet-5"):  # ohne eu.-Praefix -> verboten
        with pytest.raises(RuntimeError) as ei:
            llm.call_bedrock({"bedrock_api_key": "k", "bedrock_model_id": bad},
                             "S", "U")
        assert "eu." in str(ei.value)


def test_call_bedrock_429_backoff_then_success(monkeypatch):
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    state = {"n": 0}

    def fake_urlopen(req, timeout=90):
        if state["n"] == 0:
            state["n"] += 1
            raise urllib.error.HTTPError(req.full_url, 429, "Too Many", {}, None)
        return _FakeResp({"output": {"message": {"content": [{"text": "danach ok"}]}}})

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_urlopen)
    out = llm.call_bedrock({"bedrock_api_key": "k", "bedrock_model_id": "eu.anthropic.claude-sonnet-5"}, "S", "U")
    assert out == "danach ok"
    assert state["n"] == 1


def test_call_bedrock_401_clean_error_no_token_leak(monkeypatch):
    """401/403 -> saubere RuntimeError OHNE Token/Body-Leak."""
    def fake_urlopen(req, timeout=90):
        raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, None)

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(RuntimeError) as ei:
        llm.call_bedrock({"bedrock_api_key": "SECRET-TOKEN-XYZ",
                          "bedrock_model_id": "eu.anthropic.claude-sonnet-5"}, "S", "U")
    assert "SECRET-TOKEN-XYZ" not in str(ei.value)
    assert "403" in str(ei.value)


# --------------------------------------------------------------------------- #
# Zwei-Modell-Split (Pivot-Plan Entscheidung 2)
# --------------------------------------------------------------------------- #
_SONNET = "eu.anthropic.claude-sonnet-5"
_HAIKU = "eu.anthropic.claude-haiku-4-5-20251001-v1:0"


def _capture_url(monkeypatch, seen):
    def fake_urlopen(req, timeout=90):
        seen["url"] = req.full_url
        seen["body"] = json.loads(req.data.decode("utf-8"))
        return _FakeResp({"output": {"message": {"content": [{"text": "ok"}]}}})

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_urlopen)


def test_bedrock_tier_fast_uses_fast_model(monkeypatch):
    """Vorstufen-Tier -> guenstiges Modell im Endpunkt-Pfad."""
    seen = {}
    _capture_url(monkeypatch, seen)
    cfg = {"bedrock_api_key": "k", "bedrock_model_id": _SONNET,
           "bedrock_model_id_fast": _HAIKU}
    llm.call_bedrock(cfg, "S", "U", tier=llm.TIER_FAST)
    assert f"/model/{_HAIKU}/converse" in seen["url"]
    # Der Entwurfs-Tier bleibt auf dem starken Modell.
    llm.call_bedrock(cfg, "S", "U", tier=llm.TIER_DRAFT)
    assert f"/model/{_SONNET}/converse" in seen["url"]


def test_bedrock_tier_fast_falls_back_to_main_model(monkeypatch):
    """Kein Vorstufen-Modell konfiguriert -> Hauptmodell (rueckwaertskompatibel).
    Ein fehlendes Setting darf keine Vorstufe brechen."""
    seen = {}
    _capture_url(monkeypatch, seen)
    llm.call_bedrock({"bedrock_api_key": "k", "bedrock_model_id": _SONNET},
                     "S", "U", tier=llm.TIER_FAST)
    assert f"/model/{_SONNET}/converse" in seen["url"]


def test_bedrock_tier_fast_also_eu_guarded(monkeypatch):
    """Der eu.-Guard prueft das TATSAECHLICH gewaehlte Modell: ein Nicht-EU-
    Vorstufenmodell wird fail-closed abgelehnt, auch wenn das Hauptmodell EU ist."""
    monkeypatch.setattr(
        llm.urllib.request, "urlopen",
        lambda *a, **k: pytest.fail("Nicht-EU-Modell darf keinen Call ausloesen"))
    cfg = {"bedrock_api_key": "k", "bedrock_model_id": _SONNET,
           "bedrock_model_id_fast": "us.anthropic.claude-haiku-4-5-20251001-v1:0"}
    with pytest.raises(RuntimeError) as ei:
        llm.call_bedrock(cfg, "S", "U", tier=llm.TIER_FAST)
    assert "eu." in str(ei.value)


# --------------------------------------------------------------------------- #
# Prompt-Caching der Wissensbasis (Pivot-Plan Entscheidung 3)
# --------------------------------------------------------------------------- #
_LONG_PREFIX = "STATISCHER-WISSENSBASIS-BLOCK " * 120     # > CACHE_MIN_PREFIX_CHARS
_MAIL = "GEHEIMER-MAILTEXT-DARF-NIE-GECACHT-WERDEN"


def test_bedrock_prompt_cache_off_by_default(monkeypatch):
    """Ohne bedrock_prompt_cache bleibt der Prompt EIN Block -- kein cachePoint.
    Default AUS, bis der cachePoint gegen echtes Bedrock verifiziert ist."""
    seen = {}
    _capture_url(monkeypatch, seen)
    system = _LONG_PREFIX + "VARIABEL"
    llm.call_bedrock({"bedrock_api_key": "k", "bedrock_model_id": _SONNET},
                     system, _MAIL, cache_system_prefix=_LONG_PREFIX)
    assert seen["body"]["system"] == [{"text": system}]


def test_bedrock_prompt_cache_inserts_cachepoint_before_mail(monkeypatch):
    """Eingeschaltet: cachePoint sitzt GENAU hinter dem statischen Praefix.

    COMPLIANCE (CLAUDE.md Regel 7 / Regel 1): der Mailinhalt steht im User-Turn
    und taucht in KEINEM system-Block auf -- er wird also nie gecacht.
    """
    seen = {}
    _capture_url(monkeypatch, seen)
    system = _LONG_PREFIX + "VARIABEL"
    llm.call_bedrock({"bedrock_api_key": "k", "bedrock_model_id": _SONNET,
                      "bedrock_prompt_cache": True},
                     system, _MAIL, cache_system_prefix=_LONG_PREFIX)
    assert seen["body"]["system"] == [
        {"text": _LONG_PREFIX},
        {"cachePoint": {"type": "default"}},
        {"text": "VARIABEL"},
    ]
    # Mailinhalt liegt ausschliesslich im User-Turn, hinter dem Cache-Punkt.
    assert seen["body"]["messages"][0]["content"] == [{"text": _MAIL}]
    assert all(_MAIL not in b.get("text", "") for b in seen["body"]["system"])


def test_bedrock_prompt_cache_skips_short_prefix(monkeypatch):
    """Unter Bedrocks Cache-Minimum waere der cachePoint wirkungslos -> weglassen."""
    seen = {}
    _capture_url(monkeypatch, seen)
    kurz = "ZU-KURZ"
    system = kurz + "REST"
    llm.call_bedrock({"bedrock_api_key": "k", "bedrock_model_id": _SONNET,
                      "bedrock_prompt_cache": True},
                     system, "U", cache_system_prefix=kurz)
    assert seen["body"]["system"] == [{"text": system}]


def test_bedrock_prompt_cache_skips_when_not_a_real_prefix(monkeypatch):
    """Defensive: passt der uebergebene Praefix nicht zum Prompt (Drift), wird
    NICHT geschnitten -- lieber kein Cache als ein falsch zerlegter Prompt."""
    seen = {}
    _capture_url(monkeypatch, seen)
    system = "ANDERER-ANFANG" + _LONG_PREFIX
    llm.call_bedrock({"bedrock_api_key": "k", "bedrock_model_id": _SONNET,
                      "bedrock_prompt_cache": True},
                     system, "U", cache_system_prefix=_LONG_PREFIX)
    assert seen["body"]["system"] == [{"text": system}]
