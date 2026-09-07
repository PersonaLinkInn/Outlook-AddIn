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
        "BEDROCK_REGION", "BEDROCK_MODEL_ID", "BEDROCK_API_KEY_SECRET_NAME",
        "AWS_BEARER_TOKEN_BEDROCK",
        # Cloud-Signale + Opt-in, damit die Fail-closed-Guards deterministisch sind.
        "WEBSITE_SITE_NAME", "CONTAINER_APP_NAME", "KUBERNETES_SERVICE_HOST",
        "ENVIRONMENT", "ALLOW_NON_EU_LLM",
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
        lambda cfg, system, user_msg, max_tokens=1200, timeout=90, **kw: "FOUNDRY_OK")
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


def test_ai_provider_env_bedrock_routes_to_bedrock_path(monkeypatch):
    """AI_PROVIDER=bedrock -> Bedrock-Pfad; Region/Modell/Key landen in der cfg."""
    _clean_provider_env(monkeypatch)
    monkeypatch.setenv("AI_PROVIDER", "bedrock")
    monkeypatch.setenv("BEDROCK_REGION", "eu-central-1")
    monkeypatch.setenv("BEDROCK_MODEL_ID", "eu.anthropic.claude-sonnet-4-6")
    monkeypatch.setenv("AWS_BEARER_TOKEN_BEDROCK", "test-bedrock-token")

    settings = load_settings()
    assert settings.ai_provider == "bedrock"
    cfg = settings.engine_cfg()
    assert cfg["ai_provider"] == "bedrock"
    assert cfg["bedrock_region"] == "eu-central-1"
    assert cfg["bedrock_model_id"] == "eu.anthropic.claude-sonnet-4-6"
    assert cfg["bedrock_api_key"] == "test-bedrock-token"

    monkeypatch.setattr(
        llm, "call_bedrock",
        lambda cfg, system, user_msg, max_tokens=1200, timeout=90, **kw: "BEDROCK_OK")
    monkeypatch.setattr(
        llm, "call_claude",
        lambda *a, **k: pytest.fail("falscher Zweig: anthropic wurde aufgerufen"))
    monkeypatch.setattr(
        llm, "call_azure_ai_inference",
        lambda *a, **k: pytest.fail("falscher Zweig: azure_ai_inference"))

    out = llm.llm_complete(cfg, "SYS", "USER")
    assert out == "BEDROCK_OK"


def test_bedrock_non_eu_region_blocked_in_cloud(monkeypatch):
    """EU-Datenresidenz: Bedrock mit Nicht-EU-Region wird im Cloud-Betrieb
    fail-closed abgelehnt; EU-Region ODER bewusstes Opt-in sind erlaubt."""
    # Nicht-EU-Region + Cloud (WEBSITE_SITE_NAME) -> RuntimeError.
    _clean_provider_env(monkeypatch)
    monkeypatch.setenv("WEBSITE_SITE_NAME", "func-app")
    monkeypatch.setenv("AI_PROVIDER", "bedrock")
    monkeypatch.setenv("BEDROCK_REGION", "us-east-1")
    with pytest.raises(RuntimeError):
        load_settings()

    # EU-Region -> erlaubt.
    _clean_provider_env(monkeypatch)
    monkeypatch.setenv("WEBSITE_SITE_NAME", "func-app")
    monkeypatch.setenv("AI_PROVIDER", "bedrock")
    monkeypatch.setenv("BEDROCK_REGION", "eu-central-1")
    assert load_settings().bedrock_region == "eu-central-1"

    # Nicht-EU-Region ABER bewusstes Opt-in -> erlaubt (dokumentierter Ausnahmefall).
    _clean_provider_env(monkeypatch)
    monkeypatch.setenv("WEBSITE_SITE_NAME", "func-app")
    monkeypatch.setenv("AI_PROVIDER", "bedrock")
    monkeypatch.setenv("BEDROCK_REGION", "us-east-1")
    monkeypatch.setenv("ALLOW_NON_EU_LLM", "1")
    assert load_settings().ai_provider == "bedrock"

    # Nicht-EU-Region lokal (kein Cloud-Signal) -> Guard inaktiv, erlaubt.
    _clean_provider_env(monkeypatch)
    monkeypatch.setenv("AI_PROVIDER", "bedrock")
    monkeypatch.setenv("BEDROCK_REGION", "us-east-1")
    assert load_settings().ai_provider == "bedrock"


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


def test_dispatch_logs_provider_but_never_prompt_content(monkeypatch, caplog):
    """Der Dispatch-Log traegt NUR den Provider-Namen (Audit "kein US-Call"),
    aber NIEMALS Prompt-/Mail-Inhalt oder Key (Datenfluss-AVV.md Abschnitt 4)."""
    _clean_provider_env(monkeypatch)
    monkeypatch.setenv("AI_PROVIDER", "azure_ai_inference")
    monkeypatch.setenv("AZURE_AI_BASE_URL", "https://foundry.eu/openai/v1/")
    monkeypatch.setenv("AZURE_AI_DEPLOYMENT", "Mistral-Large-3")
    monkeypatch.setenv("AZURE_AI_KEY", "SECRET-KEY-XYZ")
    monkeypatch.setattr(
        llm, "call_azure_ai_inference",
        lambda cfg, system, user_msg, max_tokens=1200, timeout=90, **kw: "OK")

    cfg = load_settings().engine_cfg()
    with caplog.at_level("INFO", logger="engine.llm"):
        llm.llm_complete(cfg, "GEHEIMER-BETREFF", "GEHEIMER-MAILTEXT")

    dispatch = [r.getMessage() for r in caplog.records
                if r.name == "engine.llm"]
    assert any("provider=azure_ai_inference" in m for m in dispatch)
    blob = " ".join(dispatch)
    assert "GEHEIMER-BETREFF" not in blob and "GEHEIMER-MAILTEXT" not in blob
    assert "SECRET-KEY-XYZ" not in blob
