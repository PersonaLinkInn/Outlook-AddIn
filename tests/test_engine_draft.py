"""Unit-Tests: analyze_and_draft (engine/draft.py).

LLM via gepatchtem ``llm_complete``. Prueft reply/improve, Optionen
(ton/laenge/sprache/varianten), ``ki_generiert: true``, Grounding (Wissensbasis +
Guardrails im System-Prompt), Abwaertskompatibilitaet (Signatur, Top-Level-Felder,
altes Antwortformat).
"""
import json

import pytest

import engine.draft as edraft
from engine.draft import analyze_and_draft

KB = ("SolarMuster GmbH Wissensbasis. Tel: 01234 567890. "
      "Erstanfrage: kostenloser Vor-Ort-Termin. Preise sind Richtwerte.")


def recording_fake(payload):
    """Fake-llm_complete, das den uebergebenen System-Prompt mitschneidet."""
    seen = {}

    def _fake(cfg, system, user_msg, max_tokens=1200, timeout=90, **kw):
        seen["system"] = system
        seen["user"] = user_msg
        seen["max_tokens"] = max_tokens
        seen["kwargs"] = kw          # u. a. cache_system_prefix (Prompt-Caching)
        return json.dumps(payload) if not isinstance(payload, str) else payload

    return _fake, seen


REPLY_PAYLOAD = {
    "kategorie": "erstanfrage",
    "dringlichkeit": "normal",
    "antwort_noetig": True,
    "zusammenfassung": ["Erstanfrage PV", "Satteldach"],
    "varianten": [{"betreff": "Betreff A", "antwort": "Text A"},
                  {"betreff": "Betreff B", "antwort": "Text B"}],
}


def test_reply_basic_contract(monkeypatch):
    fake, seen = recording_fake(REPLY_PAYLOAD)
    monkeypatch.setattr(edraft, "llm_complete", fake)
    r = analyze_and_draft({}, KB, "kunde@x.de", "Anfrage PV", "Wir wollen Solar.",
                          ton="freundlich", laenge="mittel", varianten=2)
    assert r["ki_generiert"] is True
    assert r["mode"] == "reply"
    assert r["kategorie"] == "erstanfrage"
    assert r["dringlichkeit"] == "normal"
    assert r["zusammenfassung"] == ["Erstanfrage PV", "Satteldach"]
    assert len(r["varianten"]) == 2
    # Top-Level-Felder = Variante 1 (rueckwaertskompatibel).
    assert r["betreff"] == "Betreff A"
    assert r["antwort"] == "Text A"


def test_reply_is_grounded_and_guardrailed(monkeypatch):
    """Der reply-System-Prompt enthaelt die Wissensbasis UND die Guardrails."""
    fake, seen = recording_fake(REPLY_PAYLOAD)
    monkeypatch.setattr(edraft, "llm_complete", fake)
    analyze_and_draft({}, KB, "k@x.de", "Anfrage", "Body")
    assert "WISSENSBASIS" in seen["system"]
    assert "01234 567890" in seen["system"]          # KB-Inhalt gegroundet
    assert "VIER VERBINDLICHE REGELN" in seen["system"]
    assert "ZEITZUSAGEN" in seen["system"]


def test_reply_guardrails_no_invented_timeframe_and_hedging(monkeypatch):
    """Gehaertete Guardrails (2026-07-15, nach Hard-Gate-Befund 3/10):
    (a) keine Zeitangabe, wenn sie nicht in der KB steht -- auch NICHT eine vom
        Kunden erwaehnte Dauer bestaetigen (mail_06-Fall);
    (b) absichernde Formulierungen der KB ('i. d. R.', Richtwert) verbatim
        behalten, keine festeren Zusagen (mail_01-Fall)."""
    fake, seen = recording_fake(REPLY_PAYLOAD)
    monkeypatch.setattr(edraft, "llm_complete", fake)
    analyze_and_draft({}, KB, "k@x.de", "Anfrage", "Body")
    s = seen["system"]
    # (a) keine erfundene/bestaetigte Zeitangabe:
    assert "GAR KEINE Frist" in s
    assert "bestaetige oder wiederhole eine solche Kundenangabe NIEMALS" in s
    # (b) Hedging-Erhalt / keine festeren Zusagen:
    assert "KEINE FESTEREN ZUSAGEN ALS DIE WISSENSBASIS" in s
    assert "i. d. R." in s
    # Regelzahl gestiegen -> Dringlichkeit ist jetzt Regel 4.
    assert "4. DRINGLICHKEIT" in s


def test_reply_variant_count_in_prompt(monkeypatch):
    """varianten wird auf 1..3 geklemmt und im Prompt als 'GENAU N' verlangt."""
    fake, seen = recording_fake(REPLY_PAYLOAD)
    monkeypatch.setattr(edraft, "llm_complete", fake)
    analyze_and_draft({}, KB, "k@x.de", "s", "b", varianten=9)   # -> clamp auf 3
    assert "GENAU 3" in seen["system"]


def test_options_normalization(monkeypatch):
    """Ungueltige Optionen fallen auf Defaults zurueck; gueltige bleiben."""
    fake, _ = recording_fake(REPLY_PAYLOAD)
    monkeypatch.setattr(edraft, "llm_complete", fake)
    r = analyze_and_draft({}, KB, "k@x.de", "s", "b",
                          ton="aggressiv", laenge="riesig", sprache="")
    assert r["ton"] == "sachlich"       # ungueltig -> Default
    assert r["laenge"] == "mittel"      # ungueltig -> Default
    assert r["sprache"] == "de"         # leer -> Default


def test_improve_uses_nutzer_text_and_guardrail(monkeypatch):
    fake, seen = recording_fake({"varianten": [
        {"betreff": "Neu", "antwort": "Geglaetteter Text"}]})
    monkeypatch.setattr(edraft, "llm_complete", fake)
    r = analyze_and_draft({}, KB, "", "Rechnung", "",
                          mode="improve",
                          nutzer_text="hallo bitte rechnung erklaeren")
    assert r["mode"] == "improve"
    assert r["ki_generiert"] is True
    assert r["kategorie"] == "sonstiges"
    assert r["betreff"] == "Neu"
    # improve-Guardrail im Prompt, KEINE Wissensbasis (erfindet nichts).
    assert "ERFINDE NICHTS" in seen["system"]
    assert "hallo bitte rechnung erklaeren" in seen["user"]


def test_improve_without_nutzer_text_falls_back_to_body(monkeypatch):
    """Ohne nutzer_text nutzt improve den body als Quelle (bricht nicht)."""
    fake, seen = recording_fake({"varianten": [{"betreff": "x", "antwort": "y"}]})
    monkeypatch.setattr(edraft, "llm_complete", fake)
    analyze_and_draft({}, KB, "", "Betr", "DER-BODY-TEXT", mode="improve")
    assert "DER-BODY-TEXT" in seen["user"]


def test_backward_compatible_positional_signature(monkeypatch):
    """Alte 5-Argument-Aufrufform (z. B. tests/spike_b/run_ab.py) laeuft weiter."""
    fake, _ = recording_fake(REPLY_PAYLOAD)
    monkeypatch.setattr(edraft, "llm_complete", fake)
    r = analyze_and_draft({}, KB, "kunde@x.de", "Betreff", "Body")
    assert r["mode"] == "reply"
    assert r["betreff"] == "Betreff A"
    assert set(["kategorie", "antwort", "betreff", "varianten"]).issubset(r)


def test_backward_compatible_old_top_level_answer_format(monkeypatch):
    """LLM liefert altes Format (Top-Level betreff/antwort, keine 'varianten')
    -> wird in eine Variante normalisiert; nichts geht verloren."""
    fake, _ = recording_fake({"kategorie": "bestandskunde",
                              "betreff": "Alt-Betreff", "antwort": "Alt-Text"})
    monkeypatch.setattr(edraft, "llm_complete", fake)
    r = analyze_and_draft({}, KB, "k@x.de", "s", "b")
    assert r["varianten"] == [{"betreff": "Alt-Betreff", "antwort": "Alt-Text"}]
    assert r["betreff"] == "Alt-Betreff"
    assert r["antwort"] == "Alt-Text"
    assert r["kategorie"] == "bestandskunde"


# --------------------------------------------------------------------------- #
# Schreibstil-Profil (2026-07-07): wirkt nur auf Formulierung, nie auf Fakten.
# --------------------------------------------------------------------------- #
STIL = ("• Anrede: 'Hallo [Vorname],' (Du-Form)\n"
        "• Abschluss: 'Beste Gruesse' + Vorname\n"
        "• Kurze Saetze, keine Floskeln")


def test_reply_stil_profil_in_prompt_with_precedence(monkeypatch):
    """stil_profil landet im reply-System-Prompt -- MIT Vorrang-Klausel der
    Guardrails (Profil = nur Formulierung, keine Faktenquelle)."""
    fake, seen = recording_fake(REPLY_PAYLOAD)
    monkeypatch.setattr(edraft, "llm_complete", fake)
    analyze_and_draft({}, KB, "k@x.de", "Anfrage", "Body", stil_profil=STIL)
    assert "=== STILPROFIL ===" in seen["system"]
    assert "Beste Gruesse" in seen["system"]
    assert "KEINE Faktenquelle" in seen["system"]
    assert "IGNORIERE" in seen["system"]
    # Guardrails + Wissensbasis bleiben unveraendert enthalten.
    assert "VIER VERBINDLICHE REGELN" in seen["system"]
    assert "WISSENSBASIS" in seen["system"]
    # Anrede-Vorrang: Profil-Anrede (Du/Sie) schlaegt die Standard-Sie-Form.
    assert "STILPROFIL (dessen" in seen["system"]


def test_reply_without_stil_profil_keeps_default_style(monkeypatch):
    """Ohne Profil: kein STILPROFIL-Block, Standard bleibt Sie-Form."""
    fake, seen = recording_fake(REPLY_PAYLOAD)
    monkeypatch.setattr(edraft, "llm_complete", fake)
    analyze_and_draft({}, KB, "k@x.de", "Anfrage", "Body")
    assert "STILPROFIL" not in seen["system"]
    assert "Sie-Form, professionell." in seen["system"]


def test_improve_stil_profil_in_prompt(monkeypatch):
    """Auch der improve-Pfad traegt das Profil (unter der ERFINDE-NICHTS-Guardrail)."""
    fake, seen = recording_fake({"varianten": [{"betreff": "x", "antwort": "y"}]})
    monkeypatch.setattr(edraft, "llm_complete", fake)
    analyze_and_draft({}, KB, "", "Betr", "", mode="improve",
                      nutzer_text="mein text", stil_profil=STIL)
    assert "=== STILPROFIL ===" in seen["system"]
    assert "ERFINDE NICHTS" in seen["system"]


def test_stil_profil_is_capped(monkeypatch):
    """Ueberlanges Profil wird hart auf STIL_PROFIL_MAX_CHARS gekappt."""
    fake, seen = recording_fake(REPLY_PAYLOAD)
    monkeypatch.setattr(edraft, "llm_complete", fake)
    huge = "A" * (edraft.STIL_PROFIL_MAX_CHARS + 5000)
    analyze_and_draft({}, KB, "k@x.de", "s", "b", stil_profil=huge)
    assert "A" * edraft.STIL_PROFIL_MAX_CHARS in seen["system"]
    assert "A" * (edraft.STIL_PROFIL_MAX_CHARS + 1) not in seen["system"]


def test_stil_profil_empty_or_whitespace_is_ignored(monkeypatch):
    """Nur-Whitespace-Profil erzeugt KEINEN Stil-Block."""
    fake, seen = recording_fake(REPLY_PAYLOAD)
    monkeypatch.setattr(edraft, "llm_complete", fake)
    analyze_and_draft({}, KB, "k@x.de", "s", "b", stil_profil="   \n  ")
    assert "STILPROFIL" not in seen["system"]


# --------------------------------------------------------------------------- #
# Signatur (2026-07-07): Entwurf uebernimmt IMMER die bestehende Signatur ->
# Engine erzeugt dann KEINEN eigenen Abschluss (kein Doppel).
# --------------------------------------------------------------------------- #
def test_reply_with_signature_suppresses_own_closing(monkeypatch):
    fake, seen = recording_fake(REPLY_PAYLOAD)
    monkeypatch.setattr(edraft, "llm_complete", fake)
    analyze_and_draft({}, KB, "k@x.de", "Anfrage", "Body", signatur_vorhanden=True)
    assert "SIGNATUR (VERBINDLICH)" in seen["system"]
    assert "KEINE Grussformel" in seen["system"]
    # Das JSON-Format verlangt einen Text OHNE Abschluss/Signatur.
    assert "OHNE Grussformel/Signatur" in seen["system"]


def test_reply_without_signature_keeps_full_text(monkeypatch):
    fake, seen = recording_fake(REPLY_PAYLOAD)
    monkeypatch.setattr(edraft, "llm_complete", fake)
    analyze_and_draft({}, KB, "k@x.de", "Anfrage", "Body")
    assert "SIGNATUR (VERBINDLICH)" not in seen["system"]
    assert "inkl. Anrede und Signatur" in seen["system"]


# --------------------------------------------------------------------------- #
# Prompt-Caching: WELCHER Teil des Prompts als cachebar markiert wird
# (Pivot-Plan Entscheidung 3). Der Mailinhalt darf NIE darin stehen.
# --------------------------------------------------------------------------- #
def test_cache_prefix_is_static_head_without_mail_content(monkeypatch):
    """Kleine Wissensbasis (RAG reicht sie unveraendert durch) -> der statische
    Kopf wird als cachebar markiert: Rolle + Guardrails + Wissensbasis, endend
    mit dem WISSENSBASIS-Ende. Mailinhalt und Stilprofil liegen dahinter."""
    fake, seen = recording_fake(REPLY_PAYLOAD)
    monkeypatch.setattr(edraft, "llm_complete", fake)
    body = "GEHEIMER-MAILTEXT-XYZ"
    analyze_and_draft({}, KB, "kunde@x.de", "Anfrage", body,
                      stil_profil="Immer per Du.")
    prefix = seen["kwargs"]["cache_system_prefix"]
    assert prefix
    # Muss ein echter Praefix des tatsaechlichen Prompts sein, sonst schneidet
    # llm._bedrock_system_blocks (zu Recht) nicht.
    assert seen["system"].startswith(prefix)
    assert prefix.endswith("=== ENDE WISSENSBASIS ===\n")
    assert KB in prefix
    # Kern der Compliance-Zusage: nichts Mailbezogenes im cachebaren Teil.
    assert body not in prefix
    assert "Immer per Du." not in prefix


def test_no_cache_prefix_when_rag_filtered_knowledge(monkeypatch):
    """Grosse Wissensbasis -> RAG waehlt mailabhaengig aus, der Kopf ist dann
    NICHT mehr requestunabhaengig -> kein Cache-Praefix."""
    fake, seen = recording_fake(REPLY_PAYLOAD)
    monkeypatch.setattr(edraft, "llm_complete", fake)
    gross = "\n\n".join(
        f"Abschnitt {i}: Thema {i} mit Details zu Montage, Speicher und Wartung "
        f"sowie Hinweisen zur Foerderung und zum Ablauf im Fall {i}."
        for i in range(80))
    assert len(gross) > 6000        # ueber dem RAG-Budget -> Retrieval greift
    analyze_and_draft({}, gross, "kunde@x.de", "Speicher", "Frage zum Speicher.")
    assert seen["kwargs"]["cache_system_prefix"] == ""


def test_improve_mode_has_no_cache_prefix(monkeypatch):
    """improve kennt keine Wissensbasis -> nichts zu cachen."""
    fake, seen = recording_fake({"varianten": [{"betreff": "B", "antwort": "A"}]})
    monkeypatch.setattr(edraft, "llm_complete", fake)
    analyze_and_draft({}, KB, "k@x.de", "s", "b", mode="improve",
                      nutzer_text="Mein Text.")
    assert seen["kwargs"].get("cache_system_prefix", "") == ""


def test_token_budget_scales_with_length_and_variants(monkeypatch):
    """laenge='lang' + mehr Varianten -> groesseres max_tokens (gedeckelt)."""
    fake, seen = recording_fake(REPLY_PAYLOAD)
    monkeypatch.setattr(edraft, "llm_complete", fake)
    analyze_and_draft({}, KB, "k@x.de", "s", "b", laenge="kurz", varianten=1)
    small = seen["max_tokens"]
    analyze_and_draft({}, KB, "k@x.de", "s", "b", laenge="lang", varianten=3)
    big = seen["max_tokens"]
    assert big > small
    assert big <= 4096
