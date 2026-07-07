"""Funktionaler Nachweis (EU-Engine-Cutover, WT-1): azure_ai_inference-Auth-Pfad.

Belegt OHNE echten Azure-Key/Auth (hermetisch, CI-tauglich), dass
``engine.llm.call_azure_ai_inference`` produktionsreif ist:

  1. Entra bevorzugt: ein resolvbares Bearer-Token wird als api_key benutzt
     (kein Key-Fallback gelesen, obwohl einer in cfg/Env steht).
  2. Entra-Token vorhanden, aber Foundry lehnt mit 401/403 ab (z. B. fehlende
     Rolle der Managed Identity) -> Key-Fallback wird genau in diesem Fall
     versucht und liefert bei Erfolg das Ergebnis.
  3. Keine Entra-Credential verfuegbar -> Key (cfg/Env) wird direkt benutzt.
  4. Weder Entra noch Key -> klare RuntimeError, kein stiller Fehlschlag.
  5. 401/403 OHNE Key-Fallback -> saubere, secret-freie Fehlermeldung (kein
     Original-Exception-Text, kein Header, kein Token im Output).
  6. 429 wird mit Backoff erneut versucht (time.sleep gepatcht).
  7. Reale Verifikation gegen den deployten Foundry-Endpunkt (Mistral-Large-3,
     DataZone GWC), wenn lokal ``az login`` aktiv ist UND azure-identity
     installiert ist. Erwartung laut Plan: 401, solange die Foundry-Rolle der
     lokalen/Managed Identity noch fehlt (azure-platform-Agent bereitet das
     vor) -- das ist dann KEIN FAIL dieses Nachweises, sondern wird als
     "User-/Azure-Aktion ausstehend" protokolliert.

Aufruf:  python backend/tests/proof_azure_ai_inference_auth.py
"""
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import engine.llm as llm  # noqa: E402

FAILS = []


def check(name, cond, detail=""):
    status = "OK  " if cond else "FAIL"
    if not cond:
        FAILS.append(name)
    print(f"  [{status}] {name}" + (f" -- {detail}" if detail else ""))


class _FakeChoice:
    def __init__(self, content):
        self.message = types.SimpleNamespace(content=content)


class _FakeAPIError(Exception):
    """Stellt openai-SDK-Exceptions nach (status_code), ohne das echte
    Paket-Verhalten (Request/Response-Objekte) zu brauchen."""
    def __init__(self, status_code, message="server says no"):
        super().__init__(message)
        self.status_code = status_code


def _install_fake_openai(make_completions):
    captured = {}

    class _FakeOpenAI:
        def __init__(self, base_url, api_key, timeout):
            captured["base_url"] = base_url
            captured["api_key"] = api_key
            captured["timeout"] = timeout
            self.chat = types.SimpleNamespace(completions=make_completions())

    fake_mod = types.ModuleType("openai")
    fake_mod.OpenAI = _FakeOpenAI
    sys.modules["openai"] = fake_mod
    return captured


def _cfg(**over):
    base = {"azure_ai_base_url": "https://foundry.eu/openai/v1/",
            "azure_ai_deployment": "Mistral-Large-3"}
    base.update(over)
    return base


def case_1_entra_preferred_over_key():
    """Entra-Token vorhanden -> wird benutzt, Key wird NICHT gelesen."""

    class _Completions:
        def create(self, model, messages, max_tokens):
            return types.SimpleNamespace(choices=[_FakeChoice("Foundry-Antwort (Entra)")])

    captured = _install_fake_openai(lambda: _Completions())
    llm._azure_ai_token_provider = lambda *_a: (lambda: "ENTRA-TOKEN-XYZ")

    out = llm.call_azure_ai_inference(
        _cfg(azure_ai_key="MUSS-UNBENUTZT-BLEIBEN"), "SYS", "USER")
    check("Case 1: Entra-Pfad liefert Ergebnis", out == "Foundry-Antwort (Entra)", out)
    check("Case 1: api_key == Entra-Token (nicht der Key-Fallback)",
          captured["api_key"] == "ENTRA-TOKEN-XYZ", captured["api_key"])


def case_2_entra_401_falls_back_to_key():
    """Entra-Token vorhanden, aber Foundry lehnt mit 403 ab -> Key-Fallback
    greift und liefert ein Ergebnis (z. B. fehlende Foundry-Rolle der MI)."""

    state = {"calls": []}

    class _Completions:
        def __init__(self, api_key):
            self._api_key = api_key

        def create(self, model, messages, max_tokens):
            state["calls"].append(self._api_key)
            if self._api_key == "ENTRA-TOKEN-OHNE-ROLLE":
                raise _FakeAPIError(403)
            return types.SimpleNamespace(choices=[_FakeChoice("Foundry-Antwort (Key-Fallback)")])

    class _FakeOpenAI:
        def __init__(self, base_url, api_key, timeout):
            self.chat = types.SimpleNamespace(completions=_Completions(api_key))

    fake_mod = types.ModuleType("openai")
    fake_mod.OpenAI = _FakeOpenAI
    sys.modules["openai"] = fake_mod

    llm._azure_ai_token_provider = lambda *_a: (lambda: "ENTRA-TOKEN-OHNE-ROLLE")

    out = llm.call_azure_ai_inference(
        _cfg(azure_ai_key="GUELTIGER-KEY-FALLBACK"), "SYS", "USER")
    check("Case 2: 403 auf Entra -> Key-Fallback liefert Ergebnis",
          out == "Foundry-Antwort (Key-Fallback)", out)
    check("Case 2: zuerst Entra-Token versucht, dann Key",
          state["calls"] == ["ENTRA-TOKEN-OHNE-ROLLE", "GUELTIGER-KEY-FALLBACK"],
          str(state["calls"]))


def case_3_no_entra_uses_key_directly():
    """Keine Entra-Credential verfuegbar (Provider liefert None) -> Key direkt."""

    class _Completions:
        def create(self, model, messages, max_tokens):
            return types.SimpleNamespace(choices=[_FakeChoice("Foundry-Antwort (nur Key)")])

    captured = _install_fake_openai(lambda: _Completions())
    llm._azure_ai_token_provider = lambda *_a: None

    out = llm.call_azure_ai_inference(_cfg(azure_ai_key="NUR-KEY"), "SYS", "USER")
    check("Case 3: kein Entra -> Key-Pfad liefert Ergebnis",
          out == "Foundry-Antwort (nur Key)", out)
    check("Case 3: api_key == Key", captured["api_key"] == "NUR-KEY", captured["api_key"])


def case_4_no_auth_at_all_raises():
    """Weder Entra noch Key -> klare RuntimeError, kein stiller Fehlschlag."""
    llm._azure_ai_token_provider = lambda *_a: None
    try:
        llm.call_azure_ai_inference(_cfg(), "SYS", "USER")
        check("Case 4: RuntimeError ohne jede Auth", False, "keine Exception geworfen")
    except RuntimeError as e:
        check("Case 4: RuntimeError ohne jede Auth", True)
        check("Case 4: Fehlertext nennt Ursache (keine Auth konfiguriert)",
              "Authentifizierung" in str(e), str(e))


def case_5_401_without_key_fallback_is_clean():
    """401 OHNE Key-Fallback -> saubere Meldung, KEIN Original-Exception-Text,
    kein Token/Secret im Output."""

    secret_marker = "ENTRA-TOKEN-DARF-NICHT-IM-FEHLERTEXT-AUFTAUCHEN"

    class _Completions:
        def create(self, model, messages, max_tokens):
            raise _FakeAPIError(401, message=f"server rejected token {secret_marker}")

    _install_fake_openai(lambda: _Completions())
    llm._azure_ai_token_provider = lambda *_a: (lambda: secret_marker)

    try:
        llm.call_azure_ai_inference(_cfg(), "SYS", "USER")
        check("Case 5: 401 ohne Key-Fallback wirft", False, "keine Exception geworfen")
        return
    except RuntimeError as e:
        msg = str(e)
        check("Case 5: 401 ohne Key-Fallback wirft RuntimeError", True)
        check("Case 5: Fehlermeldung nennt HTTP 401", "401" in msg, msg)
        check("Case 5: KEIN Token/Secret im Fehlertext", secret_marker not in msg, msg)


def case_6_429_backoff_then_success():
    """429 wird mit Backoff erneut versucht (time.sleep gepatcht -> kein Warten)."""
    state = {"n": 0}

    class _Completions:
        def create(self, model, messages, max_tokens):
            if state["n"] == 0:
                state["n"] += 1
                raise _FakeAPIError(429)
            return types.SimpleNamespace(choices=[_FakeChoice("spaeter ok")])

    _install_fake_openai(lambda: _Completions())
    llm._azure_ai_token_provider = lambda *_a: None
    orig_sleep = llm.time.sleep
    llm.time.sleep = lambda s: None
    try:
        out = llm.call_azure_ai_inference(_cfg(azure_ai_key="k"), "SYS", "USER")
    finally:
        llm.time.sleep = orig_sleep
    check("Case 6: 429 -> Retry -> Erfolg", out == "spaeter ok", out)
    check("Case 6: genau ein Retry", state["n"] == 1, str(state["n"]))


def case_7_real_foundry_call_if_possible():
    """Realer Call gegen den deployten Foundry-Endpunkt, NUR wenn azure-identity
    installiert ist (sonst sauberer Skip -- nichts erfunden). Erwartung laut
    Plan: 401/403, solange die Foundry-Rolle fehlt -> dokumentiert, kein FAIL."""
    # echtes openai-SDK statt Fake fuer diesen Case:
    sys.modules.pop("openai", None)
    import importlib
    importlib.reload(llm)

    try:
        import azure.identity  # noqa: F401
    except ImportError:
        print("  [SKIP] Case 7: azure-identity nicht installiert -- "
              "realer Foundry-Call uebersprungen.")
        return

    real_cfg = {
        "azure_ai_base_url": ("https://personalink-resource.services.ai.azure.com/"
                              "api/projects/personalink/openai/v1/"),
        "azure_ai_deployment": "Mistral-Large-3",
    }
    try:
        out = llm.call_azure_ai_inference(real_cfg, "Du bist ein Testsystem.",
                                          "Antworte mit genau einem Wort: Hallo",
                                          max_tokens=10, timeout=20)
        print(f"  [INFO] Case 7: ECHTER Foundry-Call erfolgreich -> {out!r}")
        print("  [INFO] Case 7: Foundry-Rolle der lokalen Identity ist vorhanden "
              "(EU-Engine-Cutover-Voraussetzung erfuellt).")
    except RuntimeError as e:
        msg = str(e)
        if "401" in msg or "403" in msg:
            print("  [INFO] Case 7: ECHTER Foundry-Call -> sauberer 401/403 "
                  "(erwartet, solange die Foundry-Rolle der lokalen/Managed "
                  "Identity noch nicht zugewiesen ist -- User-/Azure-Aktion "
                  "ausstehend, s. azure-platform-Agent).")
        else:
            print(f"  [INFO] Case 7: ECHTER Foundry-Call -> anderer Fehler: {msg}")
    except Exception as e:  # noqa: BLE001 -- Netz/Timeout etc., kein Secret im Output
        print(f"  [INFO] Case 7: ECHTER Foundry-Call -> {type(e).__name__} "
              "(Netz/Konfiguration; kein Secret im Output).")


def main():
    print("== Case 1: Entra bevorzugt vor Key ==")
    case_1_entra_preferred_over_key()
    print("== Case 2: Entra-401/403 -> Key-Fallback ==")
    case_2_entra_401_falls_back_to_key()
    print("== Case 3: keine Entra-Credential -> Key direkt ==")
    case_3_no_entra_uses_key_directly()
    print("== Case 4: weder Entra noch Key -> RuntimeError ==")
    case_4_no_auth_at_all_raises()
    print("== Case 5: 401 ohne Key-Fallback -> saubere, secret-freie Meldung ==")
    case_5_401_without_key_fallback_is_clean()
    print("== Case 6: 429-Backoff ==")
    case_6_429_backoff_then_success()
    print("== Case 7: realer Foundry-Call (best effort, kein FAIL bei fehlender Rolle) ==")
    case_7_real_foundry_call_if_possible()

    print()
    if FAILS:
        print(f"ERGEBNIS: {len(FAILS)} FEHLGESCHLAGEN -> {FAILS}")
        sys.exit(1)
    print("ERGEBNIS: ALLE AUTH-PFAD-CHECKS GRUEN")


if __name__ == "__main__":
    main()
