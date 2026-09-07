"""Konfiguration des Backend-Service -- ausschliesslich aus Umgebungsvariablen.

KEINE Secrets im Code. LLM-Key und alle providerspezifischen Werte kommen aus
Env ODER zur Laufzeit aus Azure Key Vault (Managed Identity, s. u.). Auth-Parameter
(Issuer/Audience/JWKS) stammen aus graph/Token-Contract.md; ``BACKEND_APP_ID`` bzw.
``BACKEND_AUDIENCE`` liefert WS-3 nach der Registrierung der Backend-Entra-App --
hier wird KEIN Wert erfunden.

Env-Var-Namen (Infra setzt die linken, Bestand/Dev nutzt die rechten -- BEIDE
werden akzeptiert, Precedence Infra-Name VOR Bestand):
  * Audience:  BACKEND_AUDIENCE (= ``api://<id>``)  ODER  BACKEND_APP_ID (bloße GUID)
  * Tenant:    AZURE_TENANT_ID                       ODER  TENANT_ID
  * Issuer:    EXPECTED_ISSUER (falls gesetzt)       SONST aus Tenant-ID abgeleitet
  * LLM-Key:   KEY_VAULT_URI + LLM_KEY_SECRET_NAME (Key Vault, Managed Identity)
               SONST  ANTHROPIC_API_KEY (Env-Fallback, lokale Dev)
  * Azure-AI-Key (Foundry/Mistral, NUR Entra-Fallback):
               KEY_VAULT_URI + AZURE_AI_KEY_SECRET_NAME (Key Vault)  SONST
               AZURE_AI_KEY (Env-Fallback). Primaer authentifiziert
               engine.llm.call_azure_ai_inference per Entra
               (DefaultAzureCredential) -- dieser Key greift nur, wenn keine
               Entra-Credential verfuegbar ist oder Foundry das Token mit
               401/403 ablehnt (fehlende Rolle der Managed Identity).
  * Provider:  AI_PROVIDER in {anthropic, azure_ai_inference} (Default
               anthropic); AZURE_AI_BASE_URL, AZURE_AI_DEPLOYMENT fuer den
               Foundry-Endpunkt.
  * Region:    REGION (Infra/Bicep-WC-1, z. B. germanywestcentral)  ODER
               SERVICE_REGION (Bestand), sonst Default ``local-dev`` -> /health.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger("backend.config")

# --- Pilot-Tenant aus graph/Token-Contract.md (keine Secrets; client-seitig bekannt) ---
PILOT_TENANT_ID = "d04b30c6-8122-4f1b-b1a7-588420b2be02"

# Default-Wissensbasis fuer den funktionalen Nachweis (Muster, fiktiv).
# Im Repo liegt sie unter tests/spike_b/; im DEPLOY-Layout (backend/.deploy/)
# gibt es kein tests/ -- dort legt build_deploy.ps1 eine wissensbasis.txt ins
# Staging-Root. Fallback-Reihenfolge (T13): tests-Pfad -> Deploy-Datei -> leer
# (KNOWLEDGE_PATH-App-Setting ueberschreibt beides).
_DEFAULT_KB = (Path(__file__).resolve().parent.parent
               / "tests" / "spike_b" / "wissensbasis_sample.txt")
_DEPLOY_KB = Path(__file__).resolve().parent.parent / "wissensbasis.txt"
if not _DEFAULT_KB.exists() and _DEPLOY_KB.exists():
    _DEFAULT_KB = _DEPLOY_KB


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def _env_bool(name: str, default: bool = False) -> bool:
    v = _env(name)
    if not v:
        return default
    return v.lower() in ("1", "true", "yes", "on")


def in_cloud_runtime() -> bool:
    """True, wenn der Service in einer Cloud-/Nicht-Dev-Umgebung laeuft.

    HOSTINGUNABHAENGIG (Security-Fix 2026-08-25): Frueher hing die Fail-closed-
    Erkennung ALLEIN an ``WEBSITE_SITE_NAME`` -- das setzt aber NUR Azure App
    Service/Functions. Ein Container-Deployment (Azure Container Apps, AKS/jedes
    Kubernetes) haette alle Fail-closed-Guards umgangen und waere fail-open
    gewesen (AUTH_DISABLED, US-Anthropic-Default, offene /docs). Wir werten daher
    mehrere Cloud-Signale ODER ein explizites ``ENVIRONMENT`` aus. Lokale Laeufe
    (pytest, ``func start``, Proof-Harnesse) setzen keines davon -> False.
    """
    if _env("ENVIRONMENT").lower() in ("production", "prod", "staging", "cloud"):
        return True
    return any(_env(v) for v in (
        "WEBSITE_SITE_NAME",         # Azure App Service / Functions
        "CONTAINER_APP_NAME",        # Azure Container Apps
        "KUBERNETES_SERVICE_HOST",   # AKS / jedes Kubernetes
    ))


@dataclass
class Settings:
    """Zur Laufzeit aus Env geladene Konfiguration."""

    # --- Service ---
    region: str = "local-dev"
    cors_origins: list = field(default_factory=lambda: ["https://localhost:3000"])
    request_timeout: int = 90               # Sekunden je LLM-Call

    # --- Engine / LLM (cfg fuer engine.llm_complete) ---
    ai_provider: str = "anthropic"
    anthropic_api_key: str = ""             # Env-Fallback ANTHROPIC_API_KEY (NIE im Code)
    model: str = "claude-sonnet-4-6"
    rag_backend: str = "local"
    knowledge_path: str = str(_DEFAULT_KB)

    # --- LLM-Key aus Key Vault (Managed Identity; Fund #1) ---
    # Setzt die Infra (functionapp.bicep). Sind beide gesetzt, zieht das Backend
    # den Key zur Laufzeit per DefaultAzureCredential aus dem Vault statt aus Env.
    key_vault_uri: str = ""                 # Env KEY_VAULT_URI
    llm_key_secret_name: str = ""           # Env LLM_KEY_SECRET_NAME

    # --- Azure-AI-Inference-Key (Foundry/Mistral) -- NUR Fallback hinter Entra ---
    # Gleiches Precedence-Muster wie der Anthropic-Key: Key Vault (wenn
    # KEY_VAULT_URI + AZURE_AI_KEY_SECRET_NAME gesetzt sind) vor Env AZURE_AI_KEY.
    # Wird in engine.llm.call_azure_ai_inference NUR verwendet, wenn keine
    # Entra-Credential verfuegbar ist oder der Foundry-Endpunkt das Entra-Token
    # mit 401/403 ablehnt (s. eu-engine-cutover-Skill, Stolperstein #1).
    azure_ai_key_secret_name: str = ""      # Env AZURE_AI_KEY_SECRET_NAME

    # --- Amazon Bedrock (AWS) -- Provider 'bedrock' ---
    # Auth per Bedrock-API-KEY (Bearer-Token), NICHT per IAM/SigV4. Precedence wie
    # bei den anderen Keys: Key Vault (KEY_VAULT_URI + BEDROCK_API_KEY_SECRET_NAME)
    # VOR Env AWS_BEARER_TOKEN_BEDROCK. DSGVO: EU-Region + EU-Inferenzprofil waehlen
    # (Default-Region eu-central-1/Frankfurt). Der Guard in load_settings() sperrt
    # eine Nicht-EU-Region im Cloud-Betrieb (ausser ALLOW_NON_EU_LLM=1).
    bedrock_region: str = "eu-central-1"        # Env BEDROCK_REGION
    bedrock_model_id: str = ""                  # Env BEDROCK_MODEL_ID (z. B. eu.anthropic.claude-...)
    bedrock_api_key_secret_name: str = ""       # Env BEDROCK_API_KEY_SECRET_NAME (Key Vault)
    # Zwei-Modell-Split (Pivot-Plan Entscheidung 2): guenstiges Modell fuer die
    # Vorstufen (categorize/summary/tasks). LEER = alles laeuft auf
    # bedrock_model_id (rueckwaertskompatibel). Auch hier gilt der eu.-Guard.
    bedrock_model_id_fast: str = ""             # Env BEDROCK_MODEL_ID_FAST
    # Prompt-Caching des statischen Wissensbasis-Blocks (Entscheidung 3).
    # DEFAULT AUS: gegen einen echten Bedrock-Endpunkt noch nicht erprobt --
    # erst nach dem ersten verifizierten Live-Call scharf schalten.
    bedrock_prompt_cache: bool = False          # Env BEDROCK_PROMPT_CACHE

    # --- Graph Change Notifications (server-seitige Auto-Kategorisierung) ---
    # clientState-Secret der Subscription: Key Vault (KEY_VAULT_URI +
    # NOTIFICATION_CLIENT_STATE_SECRET_NAME) VOR Env NOTIFICATION_CLIENT_STATE.
    # Wird beim Anlegen der Subscription gesetzt und bei jedem Webhook-POST
    # konstantzeitig geprueft. NIE loggen.
    notification_client_state_secret_name: str = ""  # Env NOTIFICATION_CLIENT_STATE_SECRET_NAME
    notification_client_state_env: str = ""          # Env NOTIFICATION_CLIENT_STATE (Dev-Fallback)
    # Scharfschalten der ASYNCHRONEN Verarbeitung (Graph-Load -> categorize ->
    # Kategorie setzen). Default AUS: der Webhook macht dann NUR Handshake +
    # clientState-Pruefung + 202, verarbeitet aber nicht (Deploy/Consent-gated).
    notifications_processing_enabled: bool = False   # Env NOTIFICATIONS_PROCESSING_ENABLED
    # Scharfschalten der L2-Hintergrund-Entwuerfe ("Entwurf liegt bereit":
    # Graph-Load -> Triage -> analyze_and_draft + Signatur -> createReply-Draft
    # -> Kategorie "KI - Entwurf bereit"). EIGENES Gate, Default AUS -- unabhaengig
    # von der Auto-Kategorisierung und NICHT scharfgeschaltet. Der Kern
    # (engine.build_reply_draft / backend.draftprep.prepare_reply_draft) ist ohne
    # dieses Flag offline testbar; erst das gated Verdrahten in den Worker
    # (+ Admin-Consent Mail.ReadWrite + Deploy) schaltet es scharf.
    draft_preparation_enabled: bool = False          # Env DRAFT_PREPARATION_ENABLED

    # --- Auth (graph/Token-Contract.md Sec.2) ---
    tenant_id: str = PILOT_TENANT_ID
    backend_app_id: str = ""                # bloße GUID (Env BACKEND_APP_ID / Bestand)
    backend_audience: str = ""              # api://<id> (Env BACKEND_AUDIENCE / Infra)
    expected_issuer: str = ""               # Env EXPECTED_ISSUER (optional, sonst abgeleitet)
    required_scope: str = "access_as_user"
    token_version: str = "2.0"
    clock_skew: int = 120                   # Sekunden Leeway
    auth_disabled: bool = False             # NUR lokaler Dev-Bypass (s. README)

    # --- abgeleitete Auth-Werte ---
    @property
    def issuer(self) -> str:
        # Precedence: EXPECTED_ISSUER (Infra) VOR aus Tenant-ID abgeleitetem v2.0-Issuer.
        if self.expected_issuer:
            return self.expected_issuer
        return f"https://login.microsoftonline.com/{self.tenant_id}/v2.0"

    @property
    def jwks_url(self) -> str:
        return (f"https://login.microsoftonline.com/{self.tenant_id}"
                "/discovery/v2.0/keys")

    @property
    def allowed_audiences(self) -> list:
        """aud darf die bloße Client-ID ODER die App-ID-URI sein (Sec.2.1 #3).

        Akzeptiert beide Eingabeformen (Fund #2): ``BACKEND_AUDIENCE`` (i. d. R.
        ``api://<id>``) und ``BACKEND_APP_ID`` (bloße GUID). Aus jeder Eingabe
        werden BEIDE Audience-Varianten ([GUID, api://GUID]) erzeugt, damit ein
        Token mit GUID-aud UND mit api://-aud gültig ist -- egal welcher
        Env-Name beim Deploy gesetzt wurde.
        """
        out: list = []

        def _add(raw: str) -> None:
            raw = (raw or "").strip()
            if not raw:
                return
            # Beide Formen ableiten: bloße GUID und api://GUID.
            base = raw[len("api://"):] if raw.startswith("api://") else raw
            for cand in (base, f"api://{base}"):
                if cand and cand not in out:
                    out.append(cand)

        # backend_audience (Infra-Name) zuerst, dann backend_app_id (Bestand).
        _add(self.backend_audience)
        _add(self.backend_app_id)
        return out

    @property
    def auth_configured(self) -> bool:
        return bool(self.backend_app_id or self.backend_audience)

    # --- LLM-Key-Beschaffung (Fund #1) ----------------------------------- #
    def _fetch_secret_from_vault(self, secret_name: str) -> str:
        """Holt ein Secret per Managed Identity aus dem Key Vault (generisch).

        Lazy import der Azure-SDKs INNERHALB der Funktion: ist KEY_VAULT_URI
        nicht gesetzt, wird diese Methode nie aufgerufen -> das Backend startet
        lokal ohne installierte azure-identity/azure-keyvault-secrets. Fehler
        (kein SDK, keine Identity, Vault nicht erreichbar) -> leerer String,
        damit der jeweilige Env-Fallback greifen kann. Der Secret-WERT wird
        NIE geloggt -- bei Fehlern nur der Exception-TYP.
        """
        try:
            from azure.identity import DefaultAzureCredential
            from azure.keyvault.secrets import SecretClient
        except ImportError:
            log.warning("Azure-SDKs nicht installiert -- Key-Vault-Lesepfad "
                        "fuer '%s' uebersprungen, Env-Fallback greift.",
                        secret_name)
            return ""
        try:
            credential = DefaultAzureCredential()
            client = SecretClient(vault_url=self.key_vault_uri,
                                  credential=credential)
            secret = client.get_secret(secret_name)
            return (secret.value or "").strip()
        except Exception as e:  # noqa: BLE001 -- nie den Secret-Wert loggen
            log.warning("Key Vault konnte Secret '%s' nicht lesen (%s) -- "
                        "Env-Fallback greift.", secret_name, type(e).__name__)
            return ""

    def resolve_llm_key(self) -> str:
        """LLM-Key (Anthropic) beschaffen (gecacht). Precedence:

        1. Key Vault, wenn KEY_VAULT_URI UND LLM_KEY_SECRET_NAME gesetzt sind
           (Managed Identity -- so erwartet es die Infra/functionapp.bicep).
        2. Fallback ANTHROPIC_API_KEY (Env) fuer lokale Dev.
        Ist nichts konfiguriert, bleibt der Key leer (gemockte Tests bleiben
        gruen; der echte Engine-Call wuerde sonst sauber als 502 enden).
        """
        cached = getattr(self, "_llm_key_cache", None)
        if cached is not None:
            return cached
        key = ""
        if self.key_vault_uri and self.llm_key_secret_name:
            key = self._fetch_secret_from_vault(self.llm_key_secret_name)
        if not key:
            key = self.anthropic_api_key   # Env-Fallback (lokale Dev)
        # NUR Erfolge cachen (T13): ein transienter Key-Vault-Fehler beim Cold
        # Start darf die Instanz nicht fuer ihre Lebensdauer keylos machen --
        # der naechste Aufruf versucht die Aufloesung erneut.
        if key:
            self._llm_key_cache = key
        return key

    def resolve_azure_ai_key(self) -> str:
        """Azure-AI-Inference-Key (Foundry/Mistral) beschaffen (gecacht).

        Gleiches Precedence-Muster wie ``resolve_llm_key``:
        1. Key Vault, wenn KEY_VAULT_URI UND AZURE_AI_KEY_SECRET_NAME gesetzt
           sind (Managed Identity).
        2. Fallback AZURE_AI_KEY (Env) fuer lokale Dev/A-B-Laeufe.
        Dieser Key ist im Provider 'azure_ai_inference' NUR ein Fallback --
        primaer authentifiziert engine.llm.call_azure_ai_inference per Entra
        (DefaultAzureCredential). Ist nichts konfiguriert, bleibt der Wert
        leer; der Entra-Pfad bzw. ein sauberer Fehler greift dann.
        """
        cached = getattr(self, "_azure_ai_key_cache", None)
        if cached is not None:
            return cached
        key = ""
        if self.key_vault_uri and self.azure_ai_key_secret_name:
            key = self._fetch_secret_from_vault(self.azure_ai_key_secret_name)
        if not key:
            key = _env("AZURE_AI_KEY")   # Env-Fallback (lokale Dev)
        # NUR Erfolge cachen (T13, s. resolve_llm_key).
        if key:
            self._azure_ai_key_cache = key
        return key

    def resolve_bedrock_key(self) -> str:
        """Bedrock-API-Key (Bearer-Token) beschaffen (gecacht). Precedence:

        1. Key Vault, wenn KEY_VAULT_URI UND BEDROCK_API_KEY_SECRET_NAME gesetzt
           sind (Managed Identity -- Produktions-Pfad).
        2. Fallback Env AWS_BEARER_TOKEN_BEDROCK (der von AWS-Tools/SDK erwartete
           Standard-Env-Name) fuer lokale Dev.
        Ist nichts konfiguriert, bleibt der Key leer (gemockte Tests bleiben gruen;
        der echte Bedrock-Call endet sonst sauber als 502). NIE geloggt.
        """
        cached = getattr(self, "_bedrock_key_cache", None)
        if cached is not None:
            return cached
        key = ""
        if self.key_vault_uri and self.bedrock_api_key_secret_name:
            key = self._fetch_secret_from_vault(self.bedrock_api_key_secret_name)
        if not key:
            key = _env("AWS_BEARER_TOKEN_BEDROCK")   # Env-Fallback (lokale Dev)
        # NUR Erfolge cachen (T13, s. resolve_llm_key).
        if key:
            self._bedrock_key_cache = key
        return key

    def resolve_notification_client_state(self) -> str:
        """clientState-Secret der Graph-Subscription beschaffen (gecacht).

        Precedence wie bei den LLM-Keys:
        1. Key Vault, wenn KEY_VAULT_URI UND NOTIFICATION_CLIENT_STATE_SECRET_NAME
           gesetzt sind (Managed Identity).
        2. Fallback NOTIFICATION_CLIENT_STATE (Env) fuer lokale Dev/Proof.
        Ist nichts konfiguriert, bleibt der Wert leer -> verify_client_state ist
        fail-closed und verwirft jede Notification (keine Verarbeitung). Der Wert
        wird NIE geloggt.
        """
        cached = getattr(self, "_notif_cs_cache", None)
        if cached is not None:
            return cached
        val = ""
        if self.key_vault_uri and self.notification_client_state_secret_name:
            val = self._fetch_secret_from_vault(self.notification_client_state_secret_name)
        if not val:
            val = self.notification_client_state_env
        # NUR Erfolge cachen (T13): sonst bliebe die Verarbeitung nach einem
        # transienten Vault-Fehler dauerhaft fail-closed bis zum Neustart.
        if val:
            self._notif_cs_cache = val
        return val

    def engine_cfg(self) -> dict:
        """Baut das von engine.llm_complete erwartete cfg-Dict.

        Enthaelt Keys NUR zur Laufzeit (Key Vault ODER Env) -- werden nie
        geloggt.
        """
        return {
            "ai_provider": self.ai_provider,
            "anthropic_api_key": self.resolve_llm_key(),
            "model": self.model,
            "rag_backend": self.rag_backend,
            # LLM_TIMEOUT (Sekunden) -- wird von engine.llm.llm_complete gelesen (T13).
            "timeout": self.request_timeout,
            # Azure-Zweige (optional, von WS-3/Engine spaeter befuellt):
            "azure_openai_endpoint": _env("AZURE_OPENAI_ENDPOINT"),
            "azure_openai_deployment": _env("AZURE_OPENAI_DEPLOYMENT"),
            "azure_openai_key": _env("AZURE_OPENAI_KEY"),
            "azure_ai_base_url": _env("AZURE_AI_BASE_URL"),
            "azure_ai_deployment": _env("AZURE_AI_DEPLOYMENT"),
            # Entra ist der primaere Auth-Pfad (engine/llm.py); dieser Key ist
            # NUR der dokumentierte Fallback (s. resolve_azure_ai_key).
            "azure_ai_key": self.resolve_azure_ai_key(),
            # Amazon Bedrock (Provider 'bedrock'): Region + Modell/Inferenzprofil +
            # API-Key (Bearer). Key NUR zur Laufzeit (Key Vault/Env), nie geloggt.
            "bedrock_region": self.bedrock_region,
            "bedrock_model_id": self.bedrock_model_id,
            "bedrock_model_id_fast": self.bedrock_model_id_fast,
            "bedrock_prompt_cache": self.bedrock_prompt_cache,
            "bedrock_api_key": self.resolve_bedrock_key(),
        }


def load_settings() -> Settings:
    """Liest die Konfiguration aus der Umgebung (Aufruf beim App-Start)."""
    origins = _env("CORS_ALLOWED_ORIGINS", "https://localhost:3000")
    cors = [o.strip() for o in origins.split(",") if o.strip()]
    # Sicherheit/DSGVO: keine Wildcard-Origin. Eine explizite Allowlist
    # (Add-in-Origin) ist Pflicht -- ein "*" wuerde jeden Origin zulassen und
    # damit die Herkunftsbindung aushebeln. Solche Eintraege werden verworfen.
    if "*" in cors:
        log.warning("CORS_ALLOWED_ORIGINS enthielt '*' -- Wildcard verworfen "
                    "(Allowlist-Pflicht). Verbleibende Origins: %s",
                    [o for o in cors if o != "*"] or "(keine)")
        cors = [o for o in cors if o != "*"]
    try:
        timeout = int(_env("LLM_TIMEOUT", "90"))
    except ValueError:
        timeout = 90
    # Tenant: Infra-Name AZURE_TENANT_ID hat Vorrang vor Bestand TENANT_ID,
    # sonst Pilot-Default. (Fund #2)
    tenant_id = _env("AZURE_TENANT_ID") or _env("TENANT_ID") or PILOT_TENANT_ID
    # Region: Infra-Name REGION (Bicep/WC-1 setzt REGION=<Deploy-Region>) hat
    # Vorrang vor Bestand SERVICE_REGION, sonst lokaler Default. So zeigt /health
    # nach Deploy die echte Region (z. B. germanywestcentral).

    # --- Fail-closed-Guards fuer den Cloud-Betrieb (Gesamtreview 2026-07-07,
    #     hostingunabhaengig gehaertet 2026-08-25) --- #
    # Cloud-Erkennung jetzt ueber in_cloud_runtime() (mehrere Signale +
    # ENVIRONMENT), nicht mehr allein ueber WEBSITE_SITE_NAME -- sonst umgeht ein
    # Container-/K8s-Deployment die Guards (fail-open). Lokale Laeufe (pytest,
    # func start, Proof-Harnesse) treffen keines der Signale -> Guards inaktiv.
    in_cloud = in_cloud_runtime()
    if in_cloud and _env_bool("AUTH_DISABLED", False):
        raise RuntimeError(
            "AUTH_DISABLED=true ist im Cloud-Betrieb verboten: der Dev-Bypass "
            "wuerde alle Endpunkte (inkl. /draft mit Mail-Inhalten) anonym "
            "oeffnen. App-Setting AUTH_DISABLED entfernen.")
    provider_env = _env("AI_PROVIDER").lower()
    if in_cloud and not provider_env:
        raise RuntimeError(
            "AI_PROVIDER ist im Cloud-Betrieb nicht gesetzt: ohne explizite "
            "Provider-Wahl griffe der US-Anthropic-Default und Mail-Inhalte "
            "gingen an api.anthropic.com (EU-Datenresidenz-Sperre, fail-closed "
            "statt fail-open). App-Setting AI_PROVIDER explizit setzen.")
    # EU-Datenresidenz-Sperre (Security-Fix 2026-08-25): Der 'anthropic'-Pfad
    # ruft api.anthropic.com (US-global, in engine/llm.py hartkodiert, KEINE
    # EU-Region-Option). Ein explizit gesetztes AI_PROVIDER=anthropic wurde bisher
    # akzeptiert -> personenbezogene Mail-Inhalte Dritter haetten die EU verlassen.
    # Im Cloud-Betrieb daher NUR mit ausdruecklichem, dokumentiertem Opt-in
    # (ALLOW_NON_EU_LLM=1, ausschliesslich fuer Nicht-PII-/Dev-Zwecke) zulaessig.
    if (in_cloud and provider_env == "anthropic"
            and not _env_bool("ALLOW_NON_EU_LLM", False)):
        raise RuntimeError(
            "AI_PROVIDER=anthropic ist im Cloud-Betrieb gesperrt: der Anthropic-"
            "Endpunkt (api.anthropic.com) ist US-global und wuerde Mail-Inhalte "
            "aus der EU herausrouten (EU-Datenresidenz). EU-Provider "
            "'azure_ai_inference' (Foundry DataZone EU) verwenden. Nur bewusst "
            "fuer Nicht-PII-/Dev-Zwecke per ALLOW_NON_EU_LLM=1 freischaltbar.")
    # EU-Datenresidenz-Sperre fuer Amazon Bedrock (AWS, 2026-08-28): Bedrock ist
    # nur EU-resident, wenn die Runtime-Region eine EU-Region ist (eu-*, z. B.
    # eu-central-1 Frankfurt). Bei einer Nicht-EU-Region gingen Mail-Inhalte an
    # einen US-/aussereuropaeischen Bedrock-Endpunkt -> im Cloud-Betrieb gesperrt
    # (analog zum US-Anthropic-Pfad), ausser bewusstem ALLOW_NON_EU_LLM=1.
    if in_cloud and provider_env == "bedrock":
        bedrock_region = _env("BEDROCK_REGION", "eu-central-1").lower()
        if (not bedrock_region.startswith("eu-")
                and not _env_bool("ALLOW_NON_EU_LLM", False)):
            raise RuntimeError(
                f"AI_PROVIDER=bedrock mit Nicht-EU-Region '{bedrock_region}' ist "
                "im Cloud-Betrieb gesperrt: Mail-Inhalte wuerden die EU verlassen. "
                "Eine EU-Region setzen (z. B. BEDROCK_REGION=eu-central-1) und ein "
                "EU-Inferenzprofil (eu.anthropic.*). Nur bewusst per "
                "ALLOW_NON_EU_LLM=1 freischaltbar.")

    return Settings(
        region=_env("REGION") or _env("SERVICE_REGION") or "local-dev",
        cors_origins=cors,
        request_timeout=timeout,
        ai_provider=_env("AI_PROVIDER", "anthropic").lower(),
        anthropic_api_key=_env("ANTHROPIC_API_KEY"),
        model=_env("LLM_MODEL", "claude-sonnet-4-6"),
        rag_backend=_env("RAG_BACKEND", "local").lower(),
        knowledge_path=_env("KNOWLEDGE_PATH", str(_DEFAULT_KB)),
        # LLM-Key aus Key Vault (Fund #1) -- Infra-App-Settings:
        key_vault_uri=_env("KEY_VAULT_URI"),
        llm_key_secret_name=_env("LLM_KEY_SECRET_NAME"),
        azure_ai_key_secret_name=_env("AZURE_AI_KEY_SECRET_NAME"),
        # Amazon Bedrock (Provider 'bedrock'): EU-Default-Region, Modell/Inferenz-
        # profil und Key-Vault-Secret-Name des Bedrock-API-Keys.
        bedrock_region=_env("BEDROCK_REGION", "eu-central-1"),
        bedrock_model_id=_env("BEDROCK_MODEL_ID"),
        bedrock_model_id_fast=_env("BEDROCK_MODEL_ID_FAST"),
        bedrock_prompt_cache=_env_bool("BEDROCK_PROMPT_CACHE", False),
        bedrock_api_key_secret_name=_env("BEDROCK_API_KEY_SECRET_NAME"),
        # Graph Change Notifications (server-seitige Auto-Kategorisierung):
        notification_client_state_secret_name=_env("NOTIFICATION_CLIENT_STATE_SECRET_NAME"),
        notification_client_state_env=_env("NOTIFICATION_CLIENT_STATE"),
        notifications_processing_enabled=_env_bool("NOTIFICATIONS_PROCESSING_ENABLED", False),
        draft_preparation_enabled=_env_bool("DRAFT_PREPARATION_ENABLED", False),
        # Auth (Fund #2) -- beide Env-Namen werden akzeptiert:
        tenant_id=tenant_id,
        backend_app_id=_env("BACKEND_APP_ID"),
        backend_audience=_env("BACKEND_AUDIENCE"),
        expected_issuer=_env("EXPECTED_ISSUER"),
        required_scope=_env("REQUIRED_SCOPE", "access_as_user"),
        auth_disabled=_env_bool("AUTH_DISABLED", False),
    )
