#!/usr/bin/env python3
"""
Spike-B A/B-Harness: Claude (Baseline) vs. Mistral-Large-3 EU (Azure AI Foundry)
Liest Konfiguration aus Umgebungsvariablen — KEIN Secret im Code.

WICHTIG: Dieser Harness ruft IMMER ``engine.draft.analyze_and_draft`` auf, also
DENSELBEN (gehaerteten) System-Prompt, den auch das Backend produktiv nutzt
(``engine/draft.py``, ``GUARDRAILS``-Konstante). Es gibt KEINE eigene
Prompt-Kopie hier -- Re-Runs gegen einen neuen Prompt-Stand brauchen keine
Aenderung an diesem Skript.

Env-Vars (echter Lauf):
  ANTHROPIC_API_KEY   — Claude Baseline
  ANTHROPIC_MODEL     — (optional, default: claude-sonnet-4-6)
  AZURE_AI_BASE_URL   — Foundry-Projektendpunkt + /openai/v1/
  AZURE_AI_DEPLOYMENT — (optional, default: Mistral-Large-3)
  AZURE_AI_KEY        — Key-Auth-Fallback (bevorzugt: Entra via DefaultAzureCredential)

Headless-Mock-Modus (KEINE echten Keys/Netzcalls noetig):
  SPIKE_B_MOCK=1 python tests/spike_b/run_ab.py
  ODER: python tests/spike_b/run_ab.py --mock

  Patcht engine.llm.call_claude / call_azure_ai_inference auf deterministische,
  schema-treue Fake-Antworten. Beweist, dass die GESAMTE Pipeline (Provider-Cfg
  -> retrieve_context -> gehaerteter Prompt -> JSON-Parsing -> Ergebnis-Datei)
  durchlaeuft -- ohne ANTHROPIC_API_KEY/AZURE_AI_* und ohne Netz. Ersetzt NICHT
  den echten A/B-Lauf (der reale Qualitaetsunterschied kommt nur von echten
  Modell-Antworten), dient nur der Selbst-Verifikation des Harness.
"""
import json
import os
import sys
import time
from pathlib import Path

# engine/ muss im PYTHONPATH sein (oder: sys.path.insert fuer lokales Testen)
sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from engine.draft import analyze_and_draft

MAILS_FILE = Path(__file__).parent / "test_mails.json"
KB_FILE = Path(__file__).parent / "wissensbasis_sample.txt"
STIL_FILE = Path(__file__).parent / "stil_profil_sample.txt"
RESULTS_DIR = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)

MOCK_MODE = "--mock" in sys.argv or os.environ.get("SPIKE_B_MOCK", "").strip().lower() in (
    "1", "true", "yes", "on",
)

# EU-only-Lauf fuers Absolut-Gate: nur den Challenger fahren (kein ANTHROPIC_API_KEY
# noetig). Der Absolut-Vergleich braucht Anthropic ohnehin nicht.
CHALLENGER_ONLY = "--challenger-only" in sys.argv or os.environ.get(
    "SPIKE_B_CHALLENGER_ONLY", "").strip().lower() in ("1", "true", "yes", "on")


def _load_stil_profil() -> str:
    """Synthetisches Stilprofil, damit der A/B-Lauf den PRODUKTIONS-Prompt trifft
    (Stilblock ist seit 2026-07-07 immer aktiv). Env SPIKE_B_STIL ueberschreibt den
    Pfad; leer/'none' -> ohne Stilprofil (alter Prompt-Stand)."""
    override = os.environ.get("SPIKE_B_STIL", "").strip()
    if override.lower() in ("none", "off", "0"):
        return ""
    path = Path(override) if override else STIL_FILE
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _install_mock_llm():
    """Patcht engine.llm.call_claude/call_azure_ai_inference mit deterministischen,
    schema-treuen Fakes -- kein Netz, kein Key noetig. Wird VOR den Provider-Aufrufen
    importiert/gepatcht; engine.draft.llm_complete dispatcht weiterhin normal nach
    cfg['ai_provider'], nur der eigentliche HTTP/SDK-Call ist gefakt."""
    import engine.llm as llm_mod

    def _fake_body(provider_label, mail_subject):
        return (
            f"Sehr geehrte Damen und Herren,\n\nvielen Dank fuer Ihre Anfrage "
            f"'{mail_subject}'. [MOCK-ANTWORT, Provider={provider_label}, kein "
            f"echter Modell-Call.] Wir melden uns mit den naechsten Schritten.\n\n"
            f"Mit freundlichen Gruessen\nSolarMuster GmbH"
        )

    def fake_call_claude(api_key, model, system, user_msg, max_tokens=1200, timeout=90):
        subject = user_msg.split("Betreff:", 1)[-1].splitlines()[0].strip()
        return json.dumps({
            "kategorie": "erstanfrage",
            "dringlichkeit": "normal",
            "antwort_noetig": True,
            "zusammenfassung": ["Mock-Zusammenfassung Baseline"],
            "varianten": [{
                "betreff": f"Re: {subject}",
                "antwort": _fake_body("anthropic", subject),
            }],
        })

    def fake_call_azure_ai_inference(cfg, system, user_msg, max_tokens=1200, timeout=90, **kw):
        subject = user_msg.split("Betreff:", 1)[-1].splitlines()[0].strip()
        return json.dumps({
            "kategorie": "erstanfrage",
            "dringlichkeit": "normal",
            "antwort_noetig": True,
            "zusammenfassung": ["Mock-Zusammenfassung EU"],
            "varianten": [{
                "betreff": f"Re: {subject}",
                "antwort": _fake_body("azure_ai_inference", subject),
            }],
        })

    llm_mod.call_claude = fake_call_claude
    llm_mod.call_azure_ai_inference = fake_call_azure_ai_inference


def make_cfg(provider: str) -> dict:
    if provider == "anthropic":
        api_key = os.environ.get("ANTHROPIC_API_KEY", "")
        if not api_key and not MOCK_MODE:
            raise RuntimeError(
                "Env-Var ANTHROPIC_API_KEY ist nicht gesetzt. "
                "Bitte vor dem Start setzen (oder --mock fuer den Headless-Test)."
            )
        return {
            "ai_provider": "anthropic",
            "anthropic_api_key": api_key or "mock-key",
            "model": os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-6"),
            "rag_backend": "local",
        }
    if provider == "azure_ai_inference":
        base_url = os.environ.get("AZURE_AI_BASE_URL", "")
        if not base_url and not MOCK_MODE:
            raise RuntimeError(
                "Env-Var AZURE_AI_BASE_URL ist nicht gesetzt. "
                "Bitte vor dem Start setzen (Foundry-Endpunkt inkl. /openai/v1/, "
                "oder --mock fuer den Headless-Test)."
            )
        return {
            "ai_provider": "azure_ai_inference",
            "azure_ai_base_url": base_url or "https://mock.invalid/openai/v1/",
            "azure_ai_deployment": os.environ.get("AZURE_AI_DEPLOYMENT", "Mistral-Large-3"),
            "azure_ai_key": os.environ.get("AZURE_AI_KEY", "") or ("mock-key" if MOCK_MODE else ""),
            "rag_backend": "local",
        }
    raise ValueError(f"Unbekannter Provider: {provider}")


def run_provider(provider: str, mails: list, knowledge: str, stil_profil: str = "") -> list:
    cfg = make_cfg(provider)
    results = []
    for mail in mails:
        t0 = time.time()
        try:
            draft = analyze_and_draft(
                cfg,
                knowledge,
                sender=mail["von"],
                subject=mail["betreff"],
                body=mail["body"],
                stil_profil=stil_profil,
            )
            results.append({
                "id": mail["id"],
                "provider": provider,
                "latency_s": round(time.time() - t0, 2),
                "draft": draft,
                "error": None,
            })
        except Exception as e:
            results.append({
                "id": mail["id"],
                "provider": provider,
                "latency_s": round(time.time() - t0, 2),
                "draft": None,
                "error": str(e),
            })
        status = "OK" if results[-1]["error"] is None else "ERROR"
        print(f"  [{provider}] {mail['id']}: {status} ({results[-1]['latency_s']}s)")
    return results


def main():
    if not MAILS_FILE.exists():
        print(f"Fehler: Testmails nicht gefunden: {MAILS_FILE}", file=sys.stderr)
        sys.exit(1)
    if not KB_FILE.exists():
        print(f"Fehler: Wissensbasis nicht gefunden: {KB_FILE}", file=sys.stderr)
        sys.exit(1)

    mails = json.loads(MAILS_FILE.read_text(encoding="utf-8"))
    knowledge = KB_FILE.read_text(encoding="utf-8")
    stil_profil = _load_stil_profil()

    print("=== Spike-B A/B Run ===")
    if MOCK_MODE:
        print("*** HEADLESS-MOCK-MODUS (SPIKE_B_MOCK/--mock): kein echter API-Call, "
              "kein Key noetig. Nur Pipeline-/Wiring-Nachweis, KEIN echtes A/B-Ergebnis. ***")
        _install_mock_llm()
    providers = ["azure_ai_inference"] if CHALLENGER_ONLY else ["anthropic", "azure_ai_inference"]
    print(f"Mails: {len(mails)} | Wissensbasis: {len(knowledge)} Zeichen | "
          f"Stilprofil: {len(stil_profil)} Zeichen{' (aus)' if not stil_profil else ''} | "
          f"Provider: {', '.join(providers)}")
    all_results = []

    for provider in providers:
        print(f"\n--- Provider: {provider} ---")
        try:
            results = run_provider(provider, mails, knowledge, stil_profil)
            all_results.extend(results)
        except RuntimeError as e:
            print(f"  KONFIGURATIONSFEHLER: {e}", file=sys.stderr)
            sys.exit(1)

    out_file = RESULTS_DIR / f"ab_results_{int(time.time())}.json"
    out_file.write_text(json.dumps(all_results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nErgebnisse gespeichert: {out_file}")

    print("\n=== ENTWUERFE NEBENEINANDER ===")
    mail_ids = list(dict.fromkeys(r["id"] for r in all_results))
    for mid in mail_ids:
        print(f"\n{'='*60}")
        print(f"Mail: {mid}")
        for provider in ["anthropic", "azure_ai_inference"]:
            row = next(
                (r for r in all_results if r["id"] == mid and r["provider"] == provider),
                None,
            )
            print(f"\n  --- {provider} ---")
            if row and row["draft"]:
                print(f"  Kategorie: {row['draft'].get('kategorie')}")
                print(f"  Antwort (Auszug): {str(row['draft'].get('antwort', ''))[:300]}...")
            elif row:
                print(f"  FEHLER: {row['error']}")


if __name__ == "__main__":
    main()
