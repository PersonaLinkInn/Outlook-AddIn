#!/usr/bin/env python3
"""WS-1 Funktionsnachweis (engine-extractor).

Erzeugt fuer eine ECHTE Beispielmail aus tests/spike_b/test_mails.json + der
echten Wissensbasis je einen Output fuer:
  - /draft  mode=reply  (2 Varianten)
  - /draft  mode=improve
  - /summary
  - /categorize
  - /tasks   (Stub-Vertrag)

LIVE-Modus: Wenn ANTHROPIC_API_KEY in der Umgebung gesetzt ist, laeuft der echte
Anthropic-Pfad (engine.llm.call_claude).
DRY-RUN: Ohne Key wird KEIN Key erfunden. Stattdessen wird llm_complete pro Schritt
gemockt -- die echte Prompt-Konstruktion, das echte JSON-Parsing und das echte
Ergebnis-Schema (inkl. ki_generiert) werden voll durchlaufen; nur die LLM-Antwort
ist synthetisch. So ist der Live-Lauf 1:1 derselbe Code, sobald ein Key gesetzt ist.

Aufruf:  python -m engine._ws1_demo        (vom Projekt-Root)
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine import draft as draft_mod
from engine import summary as summary_mod
from engine import categorize as cat_mod
from engine.draft import analyze_and_draft
from engine.summary import summarize_thread
from engine.categorize import categorize_mail
from engine.tasks import extract_tasks

ROOT = Path(__file__).resolve().parent.parent
MAILS_FILE = ROOT / "tests" / "spike_b" / "test_mails.json"
KB_FILE = ROOT / "tests" / "spike_b" / "wissensbasis_sample.txt"

LIVE = bool(os.environ.get("ANTHROPIC_API_KEY"))

# --- Synthetische LLM-Antworten fuer den DRY-RUN (klar als solche markiert) ---
_FAKE = {
    "reply": json.dumps({
        "kategorie": "erstanfrage",
        "dringlichkeit": "normal",
        "antwort_noetig": True,
        "zusammenfassung": ["PV-Anfrage Einfamilienhaus", "Satteldach Sued, Speicher-Interesse"],
        "varianten": [
            {"betreff": "Ihre Anfrage zur Photovoltaik-Anlage",
             "antwort": "[DRY-RUN] Sehr geehrte Frau Reuter,\nvielen Dank fuer Ihr "
                        "Interesse. Fuer ein unverbindliches Angebot vereinbaren wir einen "
                        "kostenlosen Vor-Ort-Termin. Bitte senden Sie uns vorab Adresse, "
                        "Dachtyp, Baujahr, Ausrichtung und Jahresverbrauch (kWh). Das "
                        "schriftliche Angebot folgt innerhalb von 5 Werktagen nach dem "
                        "Termin.\nMit freundlichen Gruessen\nSolarMuster GmbH"},
            {"betreff": "Unverbindliches Angebot - naechste Schritte",
             "antwort": "[DRY-RUN] Guten Tag Frau Reuter,\ngern erstellen wir Ihnen ein "
                        "Angebot. Im ersten Schritt schauen wir bei einem kostenlosen "
                        "Vor-Ort-Termin Dach und Verbrauch an. Senden Sie uns dazu bitte "
                        "Adresse, Dachtyp, Baujahr, Ausrichtung und Jahresverbrauch.\n"
                        "Freundliche Gruesse\nSolarMuster GmbH"},
        ],
    }, ensure_ascii=False),
    "improve": json.dumps({
        "varianten": [
            {"betreff": "Rueckfrage zu meiner PV-Anfrage",
             "antwort": "[DRY-RUN] Sehr geehrte Damen und Herren,\nich hatte eine Anfrage "
                        "zu einer Photovoltaik-Anlage gestellt und wuerde gern den Stand "
                        "erfahren. Ueber eine kurze Rueckmeldung freue ich mich.\n"
                        "Mit freundlichen Gruessen"},
        ],
    }, ensure_ascii=False),
    "summary": json.dumps({
        "zusammenfassung": "[DRY-RUN] Kundin fragt ein unverbindliches PV-Angebot fuer ihr "
                           "Einfamilienhaus an; der Betrieb braucht fuer das Angebot weitere "
                           "Daten und einen Vor-Ort-Termin.",
        "kernpunkte": ["Anfrage PV-Angebot", "Satteldach, Sued", "Speicher von Interesse",
                       "Daten fehlen noch"],
        "antwortoptionen": ["Vor-Ort-Termin anbieten und Daten abfragen",
                            "Standardprozess Erstanfrage erklaeren"],
    }, ensure_ascii=False),
    "categorize": json.dumps({
        "kategorie": "erstanfrage",
        "dringlichkeit": "normal",
        "antwort_noetig": True,
        "labels": ["angebot", "photovoltaik", "speicher"],
    }, ensure_ascii=False),
}


class _Capture:
    """Mockt llm_complete: zeichnet den Prompt auf und liefert eine synthetische
    Antwort. Nur fuer den DRY-RUN aktiv."""
    def __init__(self, fake_key):
        self.fake_key = fake_key
        self.system = None
        self.user = None

    def __call__(self, cfg, system, user_msg, max_tokens=1200, timeout=90):
        self.system = system
        self.user = user_msg
        return _FAKE[self.fake_key]


def _show(titel, prompt_system, prompt_user, ergebnis):
    print("\n" + "=" * 70)
    print(titel + ("   [LIVE: Anthropic]" if LIVE else "   [DRY-RUN: synthetische LLM-Antwort]"))
    print("=" * 70)
    if prompt_system is not None:
        print("--- SYSTEM-PROMPT (Auszug, Beleg fuer Grounding/Guardrails) ---")
        print(prompt_system[:1100] + ("..." if len(prompt_system) > 1100 else ""))
        print("--- USER-MESSAGE (Auszug) ---")
        print(prompt_user[:500] + ("..." if len(prompt_user) > 500 else ""))
    print("--- ERGEBNIS-STRUKTUR ---")
    print(json.dumps(ergebnis, ensure_ascii=False, indent=2))


def main():
    mails = json.loads(MAILS_FILE.read_text(encoding="utf-8"))
    knowledge = KB_FILE.read_text(encoding="utf-8")
    mail = mails[0]  # mail_01: PV-Erstanfrage

    if LIVE:
        cfg = {"ai_provider": "anthropic",
               "anthropic_api_key": os.environ["ANTHROPIC_API_KEY"],
               "model": os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-6"),
               "rag_backend": "local"}
    else:
        cfg = {"ai_provider": "anthropic", "rag_backend": "local"}

    print(f"Beispielmail: {mail['id']} | Betreff: {mail['betreff']}")
    print(f"Wissensbasis: {len(knowledge)} Zeichen | Modus: {'LIVE' if LIVE else 'DRY-RUN'}")

    # Captures fuer den DRY-RUN (Prompt-Beleg).
    caps = {}

    # 1) /draft reply, 2 Varianten
    if not LIVE:
        caps["reply"] = _Capture("reply"); draft_mod.llm_complete = caps["reply"]
    d_reply = analyze_and_draft(cfg, knowledge, mail["von"], mail["betreff"], mail["body"],
                                ton="freundlich", laenge="mittel", sprache="de",
                                varianten=2, mode="reply")
    _show("/draft  mode=reply  (ton=freundlich, varianten=2)",
          caps["reply"].system if not LIVE else None,
          caps["reply"].user if not LIVE else None, d_reply)

    # 2) /draft improve
    nutzer_text = ("hallo ich wollte mal nachfragen wegen meiner anfrage zur solaranlage "
                   "ob es da schon was neues gibt danke")
    if not LIVE:
        caps["improve"] = _Capture("improve"); draft_mod.llm_complete = caps["improve"]
    d_improve = analyze_and_draft(cfg, knowledge, mail["von"], "Nachfrage", "",
                                  ton="förmlich", laenge="kurz", sprache="de",
                                  varianten=1, mode="improve", nutzer_text=nutzer_text)
    _show("/draft  mode=improve  (Glaettung eines Nutzer-Textes)",
          caps["improve"].system if not LIVE else None,
          caps["improve"].user if not LIVE else None, d_improve)

    # 3) /summary  (Thread aus 2 Nachrichten)
    thread = [
        {"von": mail["von"], "betreff": mail["betreff"], "body": mail["body"]},
        {"von": "SolarMuster GmbH", "betreff": "AW: " + mail["betreff"],
         "body": "Vielen Dank fuer Ihre Anfrage. Fuer ein Angebot benoetigen wir noch "
                 "Ihren Jahresverbrauch und einen Vor-Ort-Termin."},
    ]
    if not LIVE:
        caps["summary"] = _Capture("summary"); summary_mod.llm_complete = caps["summary"]
    s_out = summarize_thread(cfg, thread, knowledge=knowledge, sprache="de")
    _show("/summary  (Thread-Zusammenfassung + Antwortoptionen)",
          caps["summary"].system if not LIVE else None,
          caps["summary"].user if not LIVE else None, s_out)

    # 4) /categorize
    if not LIVE:
        caps["categorize"] = _Capture("categorize"); cat_mod.llm_complete = caps["categorize"]
    c_out = categorize_mail(cfg, mail["von"], mail["betreff"], mail["body"], sprache="de")
    _show("/categorize  (Triage)",
          caps["categorize"].system if not LIVE else None,
          caps["categorize"].user if not LIVE else None, c_out)

    # 5) /tasks  (Stub-Vertrag, kein LLM noetig)
    t_out = extract_tasks(cfg, mail["von"], mail["betreff"], mail["body"])
    _show("/tasks  (Stub mit Vertrag, volle Logik Phase 3)", None, None, t_out)

    # --- Konsistenz-Checks (funktionaler Nachweis) ---
    print("\n" + "=" * 70)
    print("CHECKS")
    print("=" * 70)
    checks = [
        ("draft.reply ki_generiert", d_reply["ki_generiert"] is True),
        ("draft.reply 2 Varianten", len(d_reply["varianten"]) == 2),
        ("draft.reply backward-compat (betreff/antwort/kategorie vorhanden)",
         all(k in d_reply for k in ("betreff", "antwort", "kategorie"))),
        ("draft.improve ki_generiert", d_improve["ki_generiert"] is True),
        ("draft.improve mode korrekt", d_improve["mode"] == "improve"),
        ("summary Pflichtfelder", all(k in s_out for k in
            ("zusammenfassung", "kernpunkte", "antwortoptionen", "ki_generiert"))),
        ("categorize Pflichtfelder", all(k in c_out for k in
            ("kategorie", "dringlichkeit", "antwort_noetig", "labels", "ki_generiert"))),
        ("tasks Stub-Vertrag", t_out["status"] == "stub" and t_out["tasks"] == []
            and t_out["ki_generiert"] is True),
    ]
    ok = True
    for name, passed in checks:
        print(f"  [{'OK' if passed else 'FAIL'}] {name}")
        ok = ok and passed
    print("\nERGEBNIS:", "ALLE CHECKS GRUEN" if ok else "FEHLER")
    if not LIVE:
        print("\nHINWEIS: DRY-RUN -- Live-Nachweis am Anthropic-Pfad braucht "
              "ANTHROPIC_API_KEY in der Umgebung. Mit gesetztem Key laeuft exakt "
              "derselbe Code live (kein Pfadwechsel).")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
