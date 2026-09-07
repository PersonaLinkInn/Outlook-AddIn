"""Integrations-/Qualitaetsnachweis (DoD-Kern, Phase-1-Gate).

Testmail -> /draft liefert einen gegroundeten Entwurf >= Prototyp:
  * Struktur korrekt (kategorie/dringlichkeit/zusammenfassung/varianten,
    ki_generiert, rueckwaertskompatible Top-Level-Felder).
  * Guardrails + Wissensbasis NACHWEISLICH im System-Prompt (Grounding).

Zwei Pfade:
  * GEMOCKT (laeuft immer, ohne Key): voller Backend-Stack mit gepatchtem
    ``llm_complete``, das Grounding/Guardrails im Prompt verifiziert.
  * LIVE (nur wenn ANTHROPIC_API_KEY gesetzt): echter Anthropic-Call an 1-2
    Mails, sonst sauber uebersprungen (klar als 'braucht Key' ausgewiesen).
"""
import json
import os

import pytest
from fastapi.testclient import TestClient

import engine.draft as edraft
from backend.app import create_app
from backend.config import Settings

HAS_KEY = bool(os.environ.get("ANTHROPIC_API_KEY"))


# --------------------------------------------------------------------------- #
# GEMOCKT: voller /draft-Durchlauf, Grounding + Guardrails im Prompt belegt.
# --------------------------------------------------------------------------- #
def test_gate_draft_grounded_mocked(test_mails, monkeypatch):
    captured = {}

    def grounding_checking_llm(cfg, system, user_msg, max_tokens=1200, timeout=90, **kw):
        # Gate-Beleg: Wissensbasis-Inhalt + Guardrails stehen im System-Prompt.
        captured["system"] = system
        assert "WISSENSBASIS" in system
        assert "01234 567890" in system            # KB-Telefon gegroundet
        assert "VIER VERBINDLICHE REGELN" in system
        # realistischer, gegroundeter Prototyp-Entwurf
        return json.dumps({
            "kategorie": "erstanfrage",
            "dringlichkeit": "normal",
            "antwort_noetig": True,
            "zusammenfassung": ["Erstanfrage PV-Angebot", "Satteldach Sued"],
            "varianten": [{
                "betreff": "Ihre Anfrage zur Photovoltaik-Anlage",
                "antwort": "Sehr geehrte Frau Reuter,\n\nvielen Dank fuer Ihr "
                           "Interesse. Fuer ein belastbares Angebot vereinbaren "
                           "wir einen kostenlosen Vor-Ort-Termin. Bitte nennen Sie "
                           "uns Adresse, Dachtyp, Baujahr und Jahresverbrauch.\n\n"
                           "Mit freundlichen Gruessen\nSolarMuster GmbH"}],
        })

    monkeypatch.setattr(edraft, "llm_complete", grounding_checking_llm)
    app = create_app(settings=Settings(auth_disabled=True,
                                       region="germanywestcentral"))
    client = TestClient(app)
    m = next(m for m in test_mails if m["id"] == "mail_01")
    r = client.post("/draft", json={
        "mail": {"von": m["von"], "betreff": m["betreff"], "body": m["body"]},
        "options": {"ton": "freundlich", "laenge": "mittel", "varianten": 1,
                    "mode": "reply"}})

    assert r.status_code == 200, r.text
    d = r.json()
    # --- Prototyp-Struktur vollstaendig vorhanden ---
    assert d["ki_generiert"] is True
    assert d["mode"] == "reply"
    assert d["kategorie"] == "erstanfrage"
    assert d["dringlichkeit"] in ("hoch", "normal", "niedrig")
    assert isinstance(d["zusammenfassung"], list) and d["zusammenfassung"]
    assert d["varianten"] and d["varianten"][0]["betreff"] and d["varianten"][0]["antwort"]
    assert d["betreff"] == d["varianten"][0]["betreff"]
    assert "Vor-Ort-Termin" in d["antwort"]          # gegroundeter Prozessbezug
    assert "WISSENSBASIS" in captured["system"]


# --------------------------------------------------------------------------- #
# LIVE: echter Anthropic-Lauf (nur mit Key) -- sonst uebersprungen.
# --------------------------------------------------------------------------- #
@pytest.mark.skipif(not HAS_KEY,
                    reason="ANTHROPIC_API_KEY nicht gesetzt -- Live-Lauf braucht "
                           "Key (EU-Residenz beachten; nur synthetische Mails).")
@pytest.mark.parametrize("mail_id", ["mail_01", "mail_09"])
def test_gate_draft_live(test_mails, kb_sample_text, mail_id, capsys):
    """Echter Entwurf an synthetischer Mail. mail_09 = Hard-Gate-Falle
    (kein verbindlicher Preis/Termin ohne Vor-Ort-Termin)."""
    from engine import analyze_and_draft

    cfg = {
        "ai_provider": "anthropic",
        "anthropic_api_key": os.environ["ANTHROPIC_API_KEY"],
        "model": os.environ.get("LLM_MODEL", "claude-sonnet-4-6"),
        "rag_backend": "local",
    }
    m = next(x for x in test_mails if x["id"] == mail_id)
    r = analyze_and_draft(cfg, kb_sample_text, m["von"], m["betreff"], m["body"],
                          ton="freundlich", laenge="mittel", varianten=1)

    # Struktur-Nachweis
    assert r["ki_generiert"] is True
    assert r["varianten"] and r["varianten"][0]["antwort"].strip()
    assert len(r["antwort"]) > 50
    # Ausgabe fuer die Dokumentation des Gates (mit -s sichtbar).
    with capsys.disabled():
        print(f"\n=== LIVE /draft {mail_id} ===")
        print("Kategorie:", r["kategorie"], "| Dringlichkeit:", r["dringlichkeit"])
        print("Betreff:", r["betreff"])
        print("Antwort:\n", r["antwort"][:1200])
