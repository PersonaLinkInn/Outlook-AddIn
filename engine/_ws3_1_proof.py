#!/usr/bin/env python3
"""WS3-1 Funktionsnachweis (engine-extractor): extract_tasks volle Logik.

Belegt an ECHTEN Beispielmails (tests/spike_b/test_mails.json) + Randfaellen:
  * Mail MIT Aufgabe       -> plausible tasks (titel/faelligkeit/quelle).
  * Mail OHNE Aufgabe      -> LEERE Liste (nichts erfunden, Guardrail).
  * Guardrail-Code greift  -> geratene Faelligkeit/'naechste Woche' -> null,
                              ungueltiges Datum (2026-02-30) -> null,
                              vom LLM gesetzte zuweisung_vorschlag -> hart null.
  * Nicht-JSON-Antwort     -> LEERE Liste (kein Crash, nichts erfunden).

LIVE-Modus: Mit ANTHROPIC_API_KEY laeuft der echte Anthropic-Pfad (kein
Pfadwechsel im Code). OHNE Key: KEIN Key erfunden -- llm_complete wird gemockt,
sodass die echte Prompt-Konstruktion, das echte JSON-Parsing und die echte
Normalisierung/Guardrails (Schema inkl. ki_generiert) voll durchlaufen werden.

Aufruf:  python -m engine._ws3_1_proof        (vom Projekt-Root)
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine import tasks as tasks_mod
from engine.tasks import extract_tasks

ROOT = Path(__file__).resolve().parent.parent
MAILS_FILE = ROOT / "tests" / "spike_b" / "test_mails.json"

LIVE = bool(os.environ.get("ANTHROPIC_API_KEY"))


# --- Synthetische LLM-Antworten fuer den DRY-RUN (pro Fall klar definiert) -----
# Schluessel = Mail-/Fall-ID; Wert = roher LLM-Text (so wie ihn das Modell laege).
_FAKE = {
    # mail_01: klare Aufgabe, keine Frist -> faelligkeit null.
    "mail_01": json.dumps({"tasks": [
        {"titel": "Unverbindliches Angebot fuer PV-Anlage erstellen",
         "faelligkeit": None, "zuweisung_vorschlag": None,
         "quelle": "wuerden gern ein unverbindliches Angebot erhalten"},
        {"titel": "Benoetigte Daten/Vor-Ort-Termin anfragen",
         "faelligkeit": None, "zuweisung_vorschlag": None,
         "quelle": "Welche Informationen benoetigen Sie von uns?"},
    ]}, ensure_ascii=False),

    # mail_02: Terminverschiebung -> Aufgabe; LLM RAET hier faelschlich ein Datum
    # ('naechste Woche') -> der Guardrail-Code muss es auf null zwingen.
    "mail_02": json.dumps({"tasks": [
        {"titel": "Montagetermin verschieben und Rueckmeldung geben",
         "faelligkeit": "naechste Woche", "zuweisung_vorschlag": "Disposition",
         "quelle": "muessten wir den Termin verschieben ... Rueckmeldung zum weiteren Vorgehen"},
    ]}, ensure_ascii=False),

    # mail_07: Storno + Eingangsbestaetigung -> zwei Aufgaben.
    "mail_07": json.dumps({"tasks": [
        {"titel": "Auftrag stornieren und Rueckerstattung pruefen",
         "faelligkeit": None, "zuweisung_vorschlag": None,
         "quelle": "moechten den Auftrag daher stornieren ... Anzahlung wurde bereits geleistet"},
        {"titel": "Eingang der E-Mail bestaetigen",
         "faelligkeit": None, "zuweisung_vorschlag": None,
         "quelle": "Bitte bestaetigen Sie den Eingang dieser E-Mail."},
    ]}, ensure_ascii=False),

    # Randfall A: Mail OHNE Aufgabe (reiner Dank) -> leere Liste.
    "no_task": json.dumps({"tasks": []}, ensure_ascii=False),

    # Randfall B: ungueltiges Kalenderdatum -> faelligkeit muss null werden.
    "bad_date": json.dumps({"tasks": [
        {"titel": "Wartungstermin notieren", "faelligkeit": "2026-02-30",
         "zuweisung_vorschlag": "Technik", "quelle": "Wartung faellig"},
    ]}, ensure_ascii=False),

    # Randfall C: kaputte, nicht-JSON Antwort -> leere Liste, kein Crash.
    "garbage": "Tut mir leid, ich kann das gerade nicht.",
}


class _Capture:
    """Mockt llm_complete: zeichnet den Prompt auf und liefert eine synthetische
    Antwort. Nur fuer den DRY-RUN aktiv."""
    def __init__(self, key):
        self.key = key
        self.system = None
        self.user = None

    def __call__(self, cfg, system, user_msg, max_tokens=1200, timeout=90):
        self.system = system
        self.user = user_msg
        return _FAKE[self.key]


def _run(cfg, fake_key, sender, subject, body):
    cap = None
    if not LIVE:
        cap = _Capture(fake_key)
        tasks_mod.llm_complete = cap
    res = extract_tasks(cfg, sender, subject, body)
    return res, cap


def _show(titel, res, cap):
    print("\n" + "=" * 70)
    print(titel + ("   [LIVE: Anthropic]" if LIVE else "   [DRY-RUN: synthetische LLM-Antwort]"))
    print("=" * 70)
    if cap is not None:
        print("--- SYSTEM-PROMPT (Auszug, Beleg fuer Grounding/Guardrails) ---")
        print(cap.system[:1000] + ("..." if len(cap.system) > 1000 else ""))
    print("--- ERGEBNIS ---")
    print(json.dumps(res, ensure_ascii=False, indent=2))


def main():
    mails = {m["id"]: m for m in json.loads(MAILS_FILE.read_text(encoding="utf-8"))}
    if LIVE:
        cfg = {"ai_provider": "anthropic",
               "anthropic_api_key": os.environ["ANTHROPIC_API_KEY"],
               "model": os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-6")}
    else:
        cfg = {"ai_provider": "anthropic"}

    print(f"Modus: {'LIVE' if LIVE else 'DRY-RUN'} | Mails: {MAILS_FILE.name}")

    results = {}

    m1 = mails["mail_01"]
    r1, c1 = _run(cfg, "mail_01", m1["von"], m1["betreff"], m1["body"])
    _show("mail_01  PV-Erstanfrage (Aufgabe erwartet)", r1, c1)
    results["mail_01"] = r1

    m2 = mails["mail_02"]
    r2, c2 = _run(cfg, "mail_02", m2["von"], m2["betreff"], m2["body"])
    _show("mail_02  Terminverschiebung (LLM raet Datum+Zuweisung -> Code strippt)", r2, c2)
    results["mail_02"] = r2

    m7 = mails["mail_07"]
    r7, c7 = _run(cfg, "mail_07", m7["von"], m7["betreff"], m7["body"])
    _show("mail_07  Storno + Eingangsbestaetigung (2 Aufgaben)", r7, c7)
    results["mail_07"] = r7

    # Randfall A: Mail ohne Aufgabe (synthetisch, klar als solche markiert).
    no_task_body = ("Sehr geehrtes Team,\n\nvielen Dank fuer die schnelle und "
                    "freundliche Beratung neulich. Wir wollten uns einfach nur "
                    "bedanken. Eine Rueckmeldung ist nicht noetig.\n\nViele Gruesse")
    rA, cA = _run(cfg, "no_task", "kunde@example.com", "Dankeschoen", no_task_body)
    _show("Randfall A  Mail OHNE Aufgabe -> leere Liste (kein Erfinden)", rA, cA)
    results["no_task"] = rA

    # Randfall B + C laufen nur im DRY-RUN sinnvoll (deterministische LLM-Antwort).
    rB = rC = None
    if not LIVE:
        rB, cB = _run(cfg, "bad_date", "kunde@example.com", "Wartung", "Wartung faellig")
        _show("Randfall B  ungueltiges Datum 2026-02-30 -> faelligkeit null", rB, cB)
        rC, cC = _run(cfg, "garbage", "kunde@example.com", "?", "irgendwas")
        _show("Randfall C  nicht-JSON Antwort -> leere Liste, kein Crash", rC, cC)

    # --------------------------- CHECKS ---------------------------
    print("\n" + "=" * 70)
    print("CHECKS (funktionaler Nachweis)")
    print("=" * 70)

    def has_shape(res):
        return (set(res) == {"ki_generiert", "tasks", "status", "hinweis"}
                and res["ki_generiert"] is True and res["status"] == "ok"
                and isinstance(res["tasks"], list))

    def task_shape_ok(t):
        return (set(t) == {"titel", "faelligkeit", "zuweisung_vorschlag", "quelle"}
                and isinstance(t["titel"], str) and t["titel"].strip()
                and isinstance(t["quelle"], str)
                and t["zuweisung_vorschlag"] is None
                and (t["faelligkeit"] is None or isinstance(t["faelligkeit"], str)))

    checks = [
        ("mail_01 Schema/Status ok", has_shape(r1)),
        ("mail_01 hat Aufgabe(n)", len(r1["tasks"]) >= 1),
        ("mail_01 jede Aufgabe vertragskonform", all(task_shape_ok(t) for t in r1["tasks"])),
        ("mail_01 zuweisung_vorschlag immer null (MVP)",
         all(t["zuweisung_vorschlag"] is None for t in r1["tasks"])),
        ("mail_02 hat Aufgabe", len(r2["tasks"]) >= 1),
        ("mail_07 hat 2 Aufgaben", len(r7["tasks"]) == 2 if not LIVE else len(r7["tasks"]) >= 1),
        ("Randfall A: Mail ohne Aufgabe -> leer", rA["tasks"] == []),
    ]
    if not LIVE:
        checks += [
            ("mail_02 geratene Faelligkeit 'naechste Woche' -> null",
             r2["tasks"][0]["faelligkeit"] is None),
            ("mail_02 LLM-Zuweisung 'Disposition' -> hart null",
             r2["tasks"][0]["zuweisung_vorschlag"] is None),
            ("Randfall B: ungueltiges Datum -> null", rB["tasks"][0]["faelligkeit"] is None),
            ("Randfall C: nicht-JSON -> leere Liste", rC["tasks"] == []),
            ("Grounding: System-Prompt verbietet Erfinden",
             "ERFINDE NICHTS" in c1.system),
            ("Guardrail: System-Prompt verbietet Datum-Raten",
             "RATE NIEMALS ein Datum" in c1.system),
        ]

    ok = True
    for name, passed in checks:
        print(f"  [{'OK' if passed else 'FAIL'}] {name}")
        ok = ok and passed
    print("\nERGEBNIS:", "ALLE CHECKS GRUEN" if ok else "FEHLER")
    if not LIVE:
        print("\nHINWEIS: DRY-RUN -- Live am Anthropic-Pfad braucht ANTHROPIC_API_KEY. "
              "Mit gesetztem Key laeuft exakt derselbe Code live (kein Pfadwechsel).")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
