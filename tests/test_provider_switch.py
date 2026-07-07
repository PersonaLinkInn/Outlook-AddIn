"""Provider-Switch End-to-End (gemockt) -- WT-3 / EU-Engine-Cutover.

Beweist, dass die Env-Var ``AI_PROVIDER`` tatsaechlich bis zum richtigen
``engine.llm``-Zweig durchgereicht wird: ``AI_PROVIDER`` -> ``backend.config.
load_settings()`` -> ``Settings.engine_cfg()`` -> ``engine.llm.llm_complete``-
Dispatch. Ergaenzt die cfg-Dict-Tests in ``tests/test_engine_llm.py`` (die den
Dispatch direkt mit einem cfg-Dict pruefen) um den vollen Weg ab der
Umgebungsvariable, wie sie das Backend (App-Settings) tatsaechlich setzt.

Kein Netz, kein echter Key -- ``call_claude``/``call_azure_ai_inference``/
``call_azure_openai`` werden gepatcht.
"""
import pytest

import engine.llm as llm
from backend.config import load_settings


def _clean_provider_env(monkeypatch):
    """Isoliert die Provider-relevanten Env-Vars von der Testumgebung."""
    for name in (
        "AI_PROVIDER", "ANTHROPIC_API_KEY", "ANTHROPIC_MODEL",
        "AZURE_AI_BASE_URL", "AZURE_AI_DEPLOYMENT", "AZURE_AI_KEY",
        "AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_DEPLOYMENT", "AZURE_OPENAI_KEY",
        "KEY_VAULT_URI", "LLM_KEY_SECRET_NAME",
    ):
        monkeypatch.delenv(name, raising=False)


def test_ai_provider_env_azure_ai_inference_routes_to_mistral_path(monkeypatch):
    """AI_PROVIDER=azure_ai_inference -> Mistral-Pfad (Foundry), NICHT Anthropic."""
    _clean_provider_env(monkeypatch)
    monkeypatch.setenv("AI_PROVIDER", "azure_ai_inference")
    monkeypatch.setenv("AZURE_AI_BASE_URL", "https://foundry.eu/openai/v1/")
    monkeypatch.setenv("AZURE_AI_DEPLOYMENT", "Mistral-Large-3")
    monkeypatch.setenv("AZURE_AI_KEY", "test-foundry-key")

    settings = load_settings()
    assert settings.ai_provider == "azure_ai_inference"
    cfg = settings.engine_cfg()
    assert cfg["ai_provider"] == "azure_ai_inference"
    assert cfg["azure_ai_base_url"] == "https://foundry.eu/openai/v1/"
    assert cfg["azure_ai_deployment"] == "Mistral-Large-3"

    monkeypatch.setattr(
        llm, "call_azure_ai_inference",
        lambda cfg, system, user_msg, max_tokens=1200, timeout=90: "FOUNDRY_OK")
    monkeypatch.setattr(
        llm, "call_claude",
        lambda *a, **k: pytest.fail("falscher Zweig: anthropic wurde aufgerufen"))
    monkeypatch.setattr(
        llm, "call_azure_openai",
        lambda *a, **k: pytest.fail("falscher Zweig: azure_openai wurde aufgerufen"))

    out = llm.llm_complete(cfg, "SYS", "USER")
    assert out == "FOUNDRY_OK"


def test_ai_provider_env_anthropic_routes_to_claude_path(monkeypatch):
    """AI_PROVIDER=anthropic -> weiterhin der Claude-Pfad, NICHT Mistral."""
    _clean_provider_env(monkeypatch)
    monkeypatch.setenv("AI_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-anthropic-key")

    settings = load_settings()
    assert settings.ai_provider == "anthropic"
    cfg = settings.engine_cfg()
    assert cfg["ai_provider"] == "anthropic"
    assert cfg["anthropic_api_key"] == "test-anthropic-key"

    monkeypatch.setattr(
        llm, "call_claude",
        lambda api_key, model, system, user_msg, max_tokens=1200, timeout=90: "CLAUDE_OK")
    monkeypatch.setattr(
        llm, "call_azure_ai_inference",
        lambda *a, **k: pytest.fail("falscher Zweig: azure_ai_inference wurde aufgerufen"))
    monkeypatch.setattr(
        llm, "call_azure_openai",
        lambda *a, **k: pytest.fail("falscher Zweig: azure_openai wurde aufgerufen"))

    out = llm.llm_complete(cfg, "SYS", "USER")
    assert out == "CLAUDE_OK"


def test_ai_provider_env_unset_defaults_to_anthropic(monkeypatch):
    """Ohne AI_PROVIDER greift weiterhin der Anthropic-Default (Fallback erhalten)."""
    _clean_provider_env(monkeypatch)
    settings = load_settings()
    assert settings.ai_provider == "anthropic"

    monkeypatch.setattr(
        llm, "call_claude",
        lambda api_key, model, system, user_msg, max_tokens=1200, timeout=90: "CLAUDE_DEFAULT_OK")
    monkeypatch.setattr(
        llm, "call_azure_ai_inference",
        lambda *a, **k: pytest.fail("falscher Zweig: azure_ai_inference wurde aufgerufen"))

    out = llm.llm_complete(settings.engine_cfg(), "SYS", "USER")
    assert out == "CLAUDE_DEFAULT_OK"
