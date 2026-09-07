"""extract_tasks: Aufgaben-/Action-Item-Extraktion aus einer Mail.

STATUS: Phase 3 / WS3-1 -- echte LLM-Extraktion (vorher Phase-1-Stub).
Erkennt konkrete, aus dem Mailtext belegbare Aufgaben fuer den Sachbearbeiter
(CRM-light). Die Anlage als Microsoft-To-Do-/Planner-Task erfolgt NICHT hier,
sondern client-seitig im Add-in nach menschlicher 4-Augen-Bestaetigung
(Skill ``crm-task-4augen``; No-Auto-Create-Invariante).

Vertrag (backend-api-design / POST /tasks) -- stabil & abwaertskompatibel:
  Input : cfg, sender, subject, body
  Output: {
            "ki_generiert": true,
            "tasks": [
              {
                "titel": str,                 # Pflicht: kurze, handlungsorientierte Aufgabe
                "faelligkeit": str | null,    # ISO-Datum (YYYY-MM-DD), nur wenn klar
                                              #   im Text -> sonst null (NICHT raten)
                "zuweisung_vorschlag": null,  # MVP: immer null (manuelle Zuweisung,
                                              #   s. u. -- KI-Vorschlag spaetere Ausbaustufe)
                "quelle": str                 # Pflicht: Textbeleg aus der Mail
              }
            ],
            "status": "ok",                   # frueher "stub" (Phase 1)
            "hinweis": str
          }

GUARDRAILS (verbindlich, doppelt abgesichert -- Prompt UND Code):
  * Keine Aufgaben erfinden. Mail ohne klare Aufgabe -> LEERE ``tasks``-Liste.
  * Keine erfundenen Faelligkeiten: nur ausdrueckliche Kalenderdaten werden als
    ISO uebernommen, alles andere -> null.
  * ``ki_generiert: true`` (EU AI Act). Keine Secrets im Code; Schluessel kommen
    ueber ``cfg``/Env (siehe llm.py).
"""
import datetime
import json
import re

from .llm import TIER_FAST, llm_complete
from ._util import INJECTION_GUARD, fence_untrusted, parse_json_block

# Obergrenze gegen ausufernde Antworten (Defense-in-Depth).
MAX_TASKS = 10

# ISO-Kalenderdatum YYYY-MM-DD; zusaetzlich auf Gueltigkeit geprueft (s. _coerce_faelligkeit).
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

EXTRACT_HINWEIS = (
    "KI-Vorschlag (EU AI Act): Diese Aufgaben sind automatisch erkannt und muessen "
    "vor der Anlage menschlich bestaetigt werden (4-Augen). Die Zuweisung an eine "
    "Person erfolgt manuell."
)

# AUSBAUSTUFE (spaeter, NICHT MVP): KI-gestuetzter Personen-/Rollen-Vorschlag in
# ``zuweisung_vorschlag``. Im MVP bleibt das Feld bewusst ``null`` (manuelle
# Zuweisung). Grund: BetrVG Paragr. 87 (Mitbestimmung bei Leistungs-/Verhaltens-
# bewertung) wird scharf, sobald die KI Personen zuweist -> erst nach Klaerung mit
# Pilotfirma/Betriebsrat. Das Feld bleibt fuer Abwaertskompatibilitaet im Schema.


def _build_system(heute):
    """System-Prompt: gegroundet auf den Mailtext, harte Guardrails, striktes JSON."""
    return (
        "Du bist ein Assistent, der aus einer eingegangenen Kunden-E-Mail die "
        "konkreten Aufgaben/Action-Items fuer den Sachbearbeiter eines deutschen "
        "Solar-/Photovoltaik-Fachbetriebs extrahiert. Erkenne NUR konkrete, "
        "umsetzbare Aufgaben, die sich klar aus dem Mailtext ergeben (z. B. "
        "'Angebot erstellen', 'Montagetermin verschieben', 'Reklamation pruefen', "
        "'Rueckfrage beantworten', 'Storno bearbeiten').\n\n"
        "VERBINDLICHE GUARDRAILS (ueberstimmen alles andere):\n"
        "1. ERFINDE NICHTS. Leite jede Aufgabe direkt und belegbar aus dem Mailtext "
        "ab. Enthaelt die Mail keine klare Aufgabe (reine Information, Danksagung, "
        "Newsletter/Werbung, Spam), gib eine LEERE Liste zurueck: {\"tasks\": []}.\n"
        "2. FAELLIGKEIT nur, wenn ein konkretes Kalenderdatum oder eine konkrete "
        "Frist AUSDRUECKLICH im Text steht. Vage Angaben ('bald', 'naechste Woche', "
        "'zeitnah', 'dringend') => faelligkeit = null. RATE NIEMALS ein Datum. "
        f"Heutiges Datum nur zur Aufloesung ausdruecklich genannter Kalenderdaten: {heute}.\n"
        "3. Keine Personen-Zuweisung. 'zuweisung_vorschlag' ist IMMER null.\n\n"
        "Antworte AUSSCHLIESSLICH mit gueltigem JSON, ohne Markdown, in genau "
        "diesem Format:\n"
        '{"tasks": [{"titel": "kurze handlungsorientierte Aufgabe (mit Verb, max ~10 Woerter)", '
        '"faelligkeit": "YYYY-MM-DD oder null", "zuweisung_vorschlag": null, '
        '"quelle": "woertlicher oder sinngemaesser Textbeleg aus der Mail"}]}\n'
        "'titel' ist Pflicht (kurz, im Imperativ/handlungsorientiert). 'quelle' ist "
        "Pflicht und MUSS sich auf den Mailtext beziehen. Maximal "
        f"{MAX_TASKS} Aufgaben. Keine Aufgabe erkannt => {{\"tasks\": []}}."
    )


def _coerce_faelligkeit(value):
    """Akzeptiert ausschliesslich ein gueltiges ISO-Kalenderdatum (YYYY-MM-DD).
    Alles andere (None, leer, 'null', Freitext, ungueltiges Datum) -> None.
    Damit kann kein geratenes/kaputtes Datum durchrutschen (Guardrail)."""
    if not isinstance(value, str):
        return None
    v = value.strip()
    if not v or v.lower() == "null":
        return None
    if not _ISO_DATE_RE.match(v):
        return None
    try:
        datetime.date.fromisoformat(v)   # echte Kalendervaliditaet (z. B. 2026-02-30 raus)
    except ValueError:
        return None
    return v


def _normalize_tasks(parsed):
    """Macht aus der (potenziell unsauberen) LLM-Ausgabe eine vertragskonforme
    Aufgabenliste und erzwingt die Guardrails im Code:
      - 'titel' Pflicht (sonst Aufgabe verworfen),
      - 'zuweisung_vorschlag' hart auf None (MVP: manuelle Zuweisung),
      - 'faelligkeit' nur als gueltiges ISO-Datum, sonst None,
      - Obergrenze MAX_TASKS.
    """
    raw = parsed.get("tasks") if isinstance(parsed, dict) else None
    if not isinstance(raw, list):
        return []
    out = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        titel = str(item.get("titel", "")).strip()
        if not titel:
            continue                       # ohne Titel keine Aufgabe (Guardrail)
        quelle = str(item.get("quelle", "")).strip()
        out.append({
            "titel": titel[:200],
            "faelligkeit": _coerce_faelligkeit(item.get("faelligkeit")),
            "zuweisung_vorschlag": None,   # MVP: bewusst null (s. Modul-Kommentar)
            "quelle": quelle,
        })
        if len(out) >= MAX_TASKS:
            break
    return out


def extract_tasks(cfg, sender, subject, body):
    """Extrahiert konkrete Aufgaben aus einer Mail (LLM, gegroundet, mit Guardrails).

    Rueckgabe siehe Modul-Docstring. Bei einer Mail ohne klare Aufgabe (oder wenn
    die LLM-Antwort nicht als JSON lesbar ist) wird eine LEERE ``tasks``-Liste
    geliefert -- es wird nichts erfunden.

    Signatur unveraendert (cfg, sender, subject, body), damit bestehende Aufrufer
    (Backend ``POST /tasks``) ohne Anpassung weiterlaufen.
    """
    heute = datetime.date.today().isoformat()
    system = _build_system(heute) + INJECTION_GUARD
    user_msg = fence_untrusted(body, sender=sender, subject=subject, limit=6000)

    # Vorstufe -> guenstiges Modell (Zwei-Modell-Split, s. engine/llm.py).
    text = llm_complete(cfg, system, user_msg, max_tokens=700, tier=TIER_FAST)
    try:
        parsed = parse_json_block(text)
    except (json.JSONDecodeError, ValueError):
        # Nicht parsebare Antwort -> nichts erfinden, leere Liste (Guardrail).
        parsed = {}

    return {
        "ki_generiert": True,
        "tasks": _normalize_tasks(parsed),
        "status": "ok",
        "hinweis": EXTRACT_HINWEIS,
    }


# Verbindliches Beispiel-Element fuer Konsumenten (Backend/Add-in/Tests), damit
# gegen das finale Task-Schema entwickelt werden kann. NICHT als echte Aufgabe
# ausliefern. ``zuweisung_vorschlag`` bleibt im Schema (Abwaertskompatibilitaet),
# ist im MVP aber stets null.
TASK_SCHEMA_BEISPIEL = {
    "titel": "Unverbindliches Angebot fuer Photovoltaik-Anlage erstellen",
    "faelligkeit": None,
    "zuweisung_vorschlag": None,
    "quelle": "...wuerden gern ein unverbindliches Angebot erhalten...",
}
