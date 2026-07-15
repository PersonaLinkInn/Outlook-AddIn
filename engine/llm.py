"""Provider-Abstraktion fuer Text-Vervollstaendigungen.

Alle Text-Anfragen laufen ueber ``llm_complete`` und werden nach
``cfg["ai_provider"]`` an den passenden Anbieter verteilt:
  - ``anthropic``           -> call_claude (HTTP, x-api-key)
  - ``azure_openai``        -> call_azure_openai (Legacy, urllib + api-key)
  - ``azure_ai_inference``  -> call_azure_ai_inference (Foundry, OpenAI-SDK, Entra)

Keine Secrets im Code. Schluessel kommen ausschliesslich aus ``cfg`` bzw.
Umgebungsvariablen (spaeter Azure Key Vault).
"""
import json
import logging
import os
import time
import urllib.error
import urllib.request

log = logging.getLogger("engine.llm")

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"

DEFAULT_AI_PROVIDER = "anthropic"
AZURE_OPENAI_API_VERSION = "2024-10-21"   # stabile GA-API-Version

# 429-Backoff SERVER-seitig bewusst kurz (max. 1 Retry nach 2 s): das Add-in hat
# einen eigenen Retry/Backoff, und unter Azure Functions (Consumption-Timeout
# ~5 min) wuerde ein langer synchroner Sleep die Function killen, bevor die
# saubere 429-Antwort rausgeht (Gesamtreview 2026-07-07, T13).
RETRY_429_MAX = 1
RETRY_429_SLEEP_BASE = 2


# ---------------------------------------------------------------------------
# Anthropic (Claude) -- HTTP-Impl. mit 429-Backoff
# ---------------------------------------------------------------------------
def call_claude(api_key, model, system, user_msg, max_tokens=1200, timeout=90):
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": user_msg}],
    }
    for attempt in range(RETRY_429_MAX + 1):
        req = urllib.request.Request(
            ANTHROPIC_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "content-type": "application/json",
                "x-api-key": api_key,
                "anthropic-version": ANTHROPIC_VERSION,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return "".join(b.get("text", "") for b in data.get("content", [])
                           if b.get("type") == "text").strip()
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < RETRY_429_MAX:
                time.sleep(RETRY_429_SLEEP_BASE * (2 ** attempt))
                continue
            raise


# ---------------------------------------------------------------------------
# Azure OpenAI (Legacy-Zweig) -- urllib + api-key Header.
# Gleiches Eingabe-/Ausgabeformat wie call_claude (system + user_msg -> Text),
# damit beide hinter llm_complete austauschbar sind.
# ---------------------------------------------------------------------------
def call_azure_openai(cfg, system, user_msg, max_tokens=1200, timeout=90):
    endpoint = (cfg.get("azure_openai_endpoint") or "").rstrip("/")
    deployment = cfg.get("azure_openai_deployment") or ""
    api_key = cfg.get("azure_openai_key") or ""
    api_ver = cfg.get("azure_openai_api_version") or AZURE_OPENAI_API_VERSION
    if not (endpoint and deployment and api_key):
        raise RuntimeError("Azure OpenAI ist nicht vollstaendig konfiguriert "
                           "(Endpoint, Deployment und Schluessel erforderlich).")
    if not isinstance(user_msg, str):
        # Multimodale Bloecke (Bild/PDF) werden hier (noch) nicht unterstuetzt.
        raise RuntimeError("Der Azure-OpenAI-Pfad unterstuetzt aktuell nur Text.")
    url = (f"{endpoint}/openai/deployments/{deployment}/chat/completions"
           f"?api-version={api_ver}")
    payload = {
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user_msg},
        ],
        "max_tokens": max_tokens,
    }
    for attempt in range(RETRY_429_MAX + 1):
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"content-type": "application/json", "api-key": api_key},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            choices = data.get("choices") or []
            if not choices:
                return ""
            return (choices[0].get("message", {}).get("content") or "").strip()
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < RETRY_429_MAX:
                time.sleep(RETRY_429_SLEEP_BASE * (2 ** attempt))
                continue
            raise


# ---------------------------------------------------------------------------
# Azure AI Inference (Foundry / Mistral-Large-3, EU DataZone)
# OpenAI-kompatibler /openai/v1/-Endpunkt via openai-SDK. Auth primaer ueber
# Entra (DefaultAzureCredential -> Bearer-Token), Fallback auf Key aus cfg/Env.
# ---------------------------------------------------------------------------
def _azure_ai_scope(base_url):
    """Waehlt die Token-Audience passend zum Endpunkt-Typ.

    Foundry-Projektendpunkte (``*.services.ai.azure.com``) verlangen die
    Audience ``https://ai.azure.com`` -- ein Token fuer
    ``cognitiveservices.azure.com`` wird dort mit HTTP 401 ("audience is
    incorrect (https://ai.azure.com)") abgelehnt (real gegen
    personalink-resource verifiziert, 2026-07-01). Klassische
    Azure-OpenAI-Endpunkte (``*.openai.azure.com`` /
    ``*.cognitiveservices.azure.com``) nutzen weiterhin
    ``cognitiveservices.azure.com``. Per Env ``AZURE_AI_TOKEN_SCOPE``
    ueberschreibbar (z. B. fuer abweichende Cloud/Endpunkt-Typen)."""
    override = (os.environ.get("AZURE_AI_TOKEN_SCOPE") or "").strip()
    if override:
        return override
    if "services.ai.azure.com" in (base_url or "").lower():
        return "https://ai.azure.com/.default"
    return "https://cognitiveservices.azure.com/.default"


def _azure_ai_token_provider(base_url):
    """Bearer-Token-Provider via Entra; None, wenn azure.identity fehlt oder
    keine Credential verfuegbar ist (dann Fallback auf Key)."""
    try:
        from azure.identity import (DefaultAzureCredential,
                                    get_bearer_token_provider)
    except ImportError:
        return None
    try:
        provider = get_bearer_token_provider(
            DefaultAzureCredential(),
            _azure_ai_scope(base_url),
        )
        # Frueh aufloesen, damit fehlende Credentials hier als Fallback greifen.
        provider()
        return provider
    except Exception:
        return None


def _http_status_of(exc):
    """Liest den HTTP-Statuscode aus einer openai-SDK-Exception, falls vorhanden.

    Liest NUR den Statuscode (int) -- niemals Body/Header/Message, damit hier
    nirgendwo aus Versehen ein Secret/Token mitgereicht wird.
    """
    status = getattr(exc, "status_code", None)
    if isinstance(status, int):
        return status
    code = getattr(exc, "code", None)
    return code if isinstance(code, int) else None


def _clean_auth_error(status):
    """Saubere, secret-freie Fehlermeldung fuer 401/403 vom Foundry-Endpunkt.

    Gibt NIE den Original-Exception-Text, den Request oder Header zurueck (die
    openai-SDK-Exception traegt ``.request``/``.response`` mit den gesendeten
    Auth-Headern -- die duerfen nicht geloggt/weitergereicht werden).
    """
    return RuntimeError(
        f"Azure AI Foundry hat die Anfrage abgelehnt (HTTP {status}). "
        "Pruefe: (1) die Managed Identity/Entra-Principal hat eine Rolle auf "
        "der Foundry-Ressource (z. B. 'Azure AI Developer' oder 'Cognitive "
        "Services User'), (2) azure_ai_base_url/azure_ai_deployment sind "
        "korrekt, (3) bei Key-Fallback ist AZURE_AI_KEY gueltig und nicht "
        "abgelaufen. Kein Token/Secret wird in dieser Meldung ausgegeben."
    )


def call_azure_ai_inference(cfg, system, user_msg, max_tokens=1200, timeout=90):
    try:
        from openai import OpenAI
    except ImportError as e:
        raise RuntimeError("Das 'openai'-SDK ist fuer den Provider "
                           "'azure_ai_inference' erforderlich "
                           "(pip install openai).") from e

    base_url = (cfg.get("azure_ai_base_url") or "").strip()
    if not base_url:
        raise RuntimeError("azure_ai_base_url ist Pflicht fuer den Provider "
                           "'azure_ai_inference' (Foundry-Projektendpunkt "
                           "inkl. /openai/v1/).")
    deployment = cfg.get("azure_ai_deployment") or ""
    if not deployment:
        raise RuntimeError("azure_ai_deployment ist Pflicht (z. B. "
                           "'Mistral-Large-3').")
    if not isinstance(user_msg, str):
        raise RuntimeError("Der Azure-AI-Inference-Pfad unterstuetzt aktuell "
                           "nur Text.")

    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user_msg},
    ]

    def _do_call(api_key):
        client = OpenAI(base_url=base_url, api_key=api_key, timeout=timeout)
        for attempt in range(RETRY_429_MAX + 1):
            try:
                resp = client.chat.completions.create(
                    model=deployment,
                    messages=messages,
                    max_tokens=max_tokens,
                )
                choices = resp.choices or []
                if not choices:
                    return ""
                return (choices[0].message.content or "").strip()
            except Exception as e:  # noqa: BLE001 -- Status auswerten, sonst durchreichen
                status = _http_status_of(e)
                if status == 429 and attempt < RETRY_429_MAX:
                    time.sleep(RETRY_429_SLEEP_BASE * (2 ** attempt))
                    continue
                raise

    # Auth bevorzugt Entra (Bearer-Token); Key (cfg/Env) ist NUR Fallback --
    # entweder weil keine Entra-Credential verfuegbar ist, oder weil ein
    # Entra-Token zwar ausgestellt wurde, der Foundry-Endpunkt es aber mit
    # 401/403 ablehnt (z. B. fehlende Rollenzuweisung der Managed Identity).
    token_provider = _azure_ai_token_provider(base_url)
    key_fallback = cfg.get("azure_ai_key") or os.environ.get("AZURE_AI_KEY") or ""

    if token_provider is not None:
        try:
            return _do_call(token_provider())
        except Exception as e:  # noqa: BLE001 -- bei 401/403 ggf. Key-Fallback
            status = _http_status_of(e)
            if status in (401, 403) and key_fallback:
                try:
                    return _do_call(key_fallback)
                except Exception as e2:
                    status2 = _http_status_of(e2)
                    if status2 in (401, 403):
                        raise _clean_auth_error(status2) from None
                    raise
            if status in (401, 403):
                raise _clean_auth_error(status) from None
            raise

    if not key_fallback:
        raise RuntimeError("Keine Authentifizierung fuer 'azure_ai_inference': "
                           "weder Entra-Credential verfuegbar noch "
                           "azure_ai_key/AZURE_AI_KEY gesetzt.")
    try:
        return _do_call(key_fallback)
    except Exception as e:  # noqa: BLE001
        status = _http_status_of(e)
        if status in (401, 403):
            raise _clean_auth_error(status) from None
        raise


# ---------------------------------------------------------------------------
# Zentraler LLM-Einstieg: verteilt nach cfg["ai_provider"].
# ---------------------------------------------------------------------------
def llm_complete(cfg, system, user_msg, max_tokens=1200, timeout=None):
    # Timeout-Aufloesung (T13): explizites Argument > cfg["timeout"] (aus
    # LLM_TIMEOUT via backend.config.engine_cfg) > Default 90 s. Damit ist das
    # App-Setting LLM_TIMEOUT erstmals tatsaechlich wirksam.
    if timeout is None:
        try:
            timeout = int(cfg.get("timeout") or 90)
        except (TypeError, ValueError):
            timeout = 90
    provider = (cfg.get("ai_provider") or DEFAULT_AI_PROVIDER).strip().lower()
    # Secret-/inhaltsfreier Audit-Trail: NUR der Provider-Name (kontrolliertes
    # Enum) -- kein Prompt, kein Key, kein Token. Erlaubt nach dem EU-Cutover die
    # Laufzeit-Bestaetigung "kein US-Call" (Datenfluss-AVV.md Abschnitt 3/4).
    log.info("LLM-Dispatch: provider=%s", provider)
    if provider == "azure_ai_inference":
        return call_azure_ai_inference(cfg, system, user_msg,
                                       max_tokens=max_tokens, timeout=timeout)
    if provider == "azure_openai":
        return call_azure_openai(cfg, system, user_msg,
                                 max_tokens=max_tokens, timeout=timeout)
    # anthropic (default)
    return call_claude(cfg.get("anthropic_api_key", ""),
                       cfg.get("model", "claude-sonnet-4-6"),
                       system, user_msg, max_tokens=max_tokens, timeout=timeout)
