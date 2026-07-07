"""Funktionaler Nachweis (EU-Engine-Cutover, WT-1): Settings.resolve_azure_ai_key().

Belegt OHNE echten Azure-Key, dass der Azure-AI-Inference-Key dasselbe
Precedence-Muster wie der Anthropic-Key (``resolve_llm_key``) hat:

  1. KEY_VAULT_URI + AZURE_AI_KEY_SECRET_NAME gesetzt UND Vault liefert einen
     Wert -> Vault-Wert gewinnt (Env AZURE_AI_KEY wird ignoriert).
  2. Vault-Lesepfad schlaegt fehl (z. B. fehlende Rolle) -> Fallback auf Env
     AZURE_AI_KEY, OHNE den Fehler zu eskalieren.
  3. Weder Vault noch Env konfiguriert -> leerer String (kein erfundener Key).
  4. ``engine_cfg()`` reicht genau diesen Wert unter ``azure_ai_key`` durch,
     der in engine.llm.call_azure_ai_inference NUR als Entra-Fallback dient.
  5. Caching: ein zweiter Aufruf liest NICHT erneut aus dem (gefakten) Vault.

Faked das Vault-SDK in sys.modules (azure.identity/azure.keyvault.secrets sind
hier nicht zwingend installiert) -- kein Netzcall, kein echtes Secret.

Aufruf:  python backend/tests/proof_resolve_azure_ai_key.py
"""
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.config import Settings  # noqa: E402

FAILS = []


def check(name, cond, detail=""):
    status = "OK  " if cond else "FAIL"
    if not cond:
        FAILS.append(name)
    print(f"  [{status}] {name}" + (f" -- {detail}" if detail else ""))


def _install_fake_vault_sdk(secret_value=None, raise_on_get=False):
    """Faked azure.identity + azure.keyvault.secrets als Module."""
    identity_mod = types.ModuleType("azure.identity")
    identity_mod.DefaultAzureCredential = lambda: object()

    secrets_mod = types.ModuleType("azure.keyvault.secrets")

    class _FakeSecret:
        def __init__(self, value):
            self.value = value

    class _FakeSecretClient:
        def __init__(self, vault_url, credential):
            pass

        def get_secret(self, name):
            if raise_on_get:
                raise RuntimeError("kein Zugriff (z. B. fehlende RBAC-Rolle)")
            return _FakeSecret(secret_value)

    secrets_mod.SecretClient = _FakeSecretClient

    azure_pkg = types.ModuleType("azure")
    azure_pkg.identity = identity_mod
    azure_pkg.keyvault = types.ModuleType("azure.keyvault")
    azure_pkg.keyvault.secrets = secrets_mod

    sys.modules["azure"] = azure_pkg
    sys.modules["azure.identity"] = identity_mod
    sys.modules["azure.keyvault"] = azure_pkg.keyvault
    sys.modules["azure.keyvault.secrets"] = secrets_mod


def _uninstall_fake_vault_sdk():
    for name in ("azure", "azure.identity", "azure.keyvault",
                "azure.keyvault.secrets"):
        sys.modules.pop(name, None)


def case_1_vault_wins_over_env():
    _install_fake_vault_sdk(secret_value="VAULT-AZURE-AI-KEY")
    try:
        s = Settings(key_vault_uri="https://kv.example.vault.azure.net/",
                    azure_ai_key_secret_name="azure-ai-key")
        # Env AZURE_AI_KEY absichtlich NICHT gesetzt -> reiner Vault-Test.
        out = s.resolve_azure_ai_key()
        check("Case 1: Vault-Wert gewinnt", out == "VAULT-AZURE-AI-KEY", out)
    finally:
        _uninstall_fake_vault_sdk()


def case_2_vault_fails_falls_back_to_env(monkeypatch_env):
    _install_fake_vault_sdk(raise_on_get=True)
    try:
        monkeypatch_env("AZURE_AI_KEY", "ENV-AZURE-AI-KEY")
        s = Settings(key_vault_uri="https://kv.example.vault.azure.net/",
                    azure_ai_key_secret_name="azure-ai-key")
        out = s.resolve_azure_ai_key()
        check("Case 2: Vault-Fehler -> Env-Fallback", out == "ENV-AZURE-AI-KEY", out)
    finally:
        _uninstall_fake_vault_sdk()


def case_3_nothing_configured_is_empty():
    s = Settings()
    out = s.resolve_azure_ai_key()
    check("Case 3: nichts konfiguriert -> leerer String", out == "", repr(out))


def case_4_engine_cfg_passes_resolved_key(monkeypatch_env):
    monkeypatch_env("AZURE_AI_KEY", "ENV-AZURE-AI-KEY-2")
    s = Settings(ai_provider="azure_ai_inference")
    cfg = s.engine_cfg()
    check("Case 4: engine_cfg() reicht resolve_azure_ai_key() durch",
          cfg.get("azure_ai_key") == "ENV-AZURE-AI-KEY-2", cfg.get("azure_ai_key"))
    check("Case 4: ai_provider unveraendert durchgereicht",
          cfg.get("ai_provider") == "azure_ai_inference", cfg.get("ai_provider"))


def case_5_caches_after_first_resolve():
    calls = {"n": 0}
    _install_fake_vault_sdk(secret_value="VAULT-VALUE")
    try:
        s = Settings(key_vault_uri="https://kv.example.vault.azure.net/",
                    azure_ai_key_secret_name="azure-ai-key")

        orig = s._fetch_secret_from_vault

        def counting(name):
            calls["n"] += 1
            return orig(name)

        s._fetch_secret_from_vault = counting
        first = s.resolve_azure_ai_key()
        second = s.resolve_azure_ai_key()
        check("Case 5: beide Aufrufe liefern denselben Wert", first == second == "VAULT-VALUE")
        check("Case 5: Vault wird nur EINMAL gelesen (gecacht)", calls["n"] == 1, str(calls["n"]))
    finally:
        _uninstall_fake_vault_sdk()


def main():
    import os

    def monkeypatch_env(name, value):
        os.environ[name] = value

    print("== Case 1: Key Vault gewinnt vor Env ==")
    case_1_vault_wins_over_env()

    print("== Case 2: Vault-Fehler -> Env-Fallback (kein Crash) ==")
    try:
        case_2_vault_fails_falls_back_to_env(monkeypatch_env)
    finally:
        os.environ.pop("AZURE_AI_KEY", None)

    print("== Case 3: nichts konfiguriert -> leer (kein erfundener Key) ==")
    case_3_nothing_configured_is_empty()

    print("== Case 4: engine_cfg() reicht den aufgeloesten Key durch ==")
    try:
        case_4_engine_cfg_passes_resolved_key(monkeypatch_env)
    finally:
        os.environ.pop("AZURE_AI_KEY", None)

    print("== Case 5: Caching -- Vault wird nicht mehrfach gelesen ==")
    case_5_caches_after_first_resolve()

    print()
    if FAILS:
        print(f"ERGEBNIS: {len(FAILS)} FEHLGESCHLAGEN -> {FAILS}")
        sys.exit(1)
    print("ERGEBNIS: ALLE RESOLVE-AZURE-AI-KEY-CHECKS GRUEN")


if __name__ == "__main__":
    main()
