"""mailcategory.py -- REINE (netz-/secret-freie) Logik fuer die server-seitige
Auto-Kategorisierung eingehender Mails mit deutschen Outlook-Kategorien.

PORTIERUNG / SPIEGEL von ``addin/src/eventCategorize.ts`` (Quelle der Wahrheit).
Damit die server-seitige Verarbeitung (Graph Change Notifications) und der
client-seitige LaunchEvent-Pfad NICHT divergieren, ist die Fachlogik hier 1:1
gespiegelt: dieselben 9 deutschen Master-Kategorien mit denselben Graph-Presets,
derselbe KI-Praefix, dieselbe deterministische Mapping-Praezedenz und dieselben
Uebergangs-/Idempotenz-Regeln. Aenderungen an der einen Seite MUESSEN hier
nachgezogen werden (Test ``tests/test_mailcategory_parity.py`` bewacht die Paritaet).

KI-Kennzeichnung (EU AI Act, Art. 50 Transparenz):
  KI-gesetzte Kategorien tragen den sichtbaren Praefix ``KI_KATEGORIE_PREFIX``.
  Dadurch sind sie (1) fuer den Nutzer klar als KI-gesetzt erkennbar und (2)
  technisch von manuell vergebenen Nutzer-Kategorien unterscheidbar -> wir fassen
  eine manuelle Kategorie NIE an. Der Praefix wird NICHT versteckt/verschleiert.

Diese Datei enthaelt KEINE Secrets, KEINE Netzcalls, KEINEN Mail-Inhalt-Speicher.
"""
from __future__ import annotations

from dataclasses import dataclass

# --------------------------------------------------------------------------- #
# KI-Kennzeichnung (spiegelt KI_KATEGORIE_PREFIX in eventCategorize.ts)
# --------------------------------------------------------------------------- #
# Sichtbarer Praefix jeder KI-gesetzten Kategorie (EU AI Act). Das mittlere
# Trennzeichen ist U+00B7 (MIDDLE DOT). Aenderung = Migrationsbedarf bestehender
# Kategorien -- MUSS mit eventCategorize.ts identisch bleiben.
KI_KATEGORIE_PREFIX = "KI · "


def is_ki_category(name: str) -> bool:
    """True, wenn ``name`` eine von uns (KI) gesetzte Kategorie ist."""
    return isinstance(name, str) and name.startswith(KI_KATEGORIE_PREFIX)


# --------------------------------------------------------------------------- #
# Master-Kategorien (deutsch, mit Outlook-/Graph-Preset-Farbe)
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class MasterCategoryDef:
    """Eine deutsche KI-Master-Kategorie (spiegelt MasterCategoryDef in TS)."""

    key: str            # stabiler, sprach-unabhaengiger Schluessel
    base_label: str     # deutscher Anzeigename OHNE KI-Praefix (Doku)
    farbe: str          # menschenlesbare Farbe (Doku)
    office_color: str   # Office.js-Preset ("Preset1")
    graph_color: str    # Graph-Preset ("preset1", POST /outlook/masterCategories)

    @property
    def display_name(self) -> str:
        """Tatsaechlicher Outlook-Kategorie-Name = KI_KATEGORIE_PREFIX + base_label."""
        return KI_KATEGORIE_PREFIX + self.base_label


# Reihenfolge/Presets identisch zu RAW_DEFS in eventCategorize.ts.
_RAW = [
    ("ZU_BEANTWORTEN",    "Zu beantworten",   "orange",     "Preset1",  "preset1"),
    ("BESPRECHUNG",       "Besprechung",      "rot",        "Preset0",  "preset0"),
    ("ZUR_KENNTNIS",      "Zur Kenntnis",     "blau",       "Preset7",  "preset7"),
    ("BENACHRICHTIGUNG",  "Benachrichtigung", "tuerkis",    "Preset5",  "preset5"),
    ("INTERNE_INFO",      "Interne Info",     "violett",    "Preset8",  "preset8"),
    ("WARTE_AUF_ANTWORT", "Warte auf Antwort", "gelb",      "Preset3",  "preset3"),
    ("MARKETING",         "Marketing",        "gruen",      "Preset4",  "preset4"),
    ("ERLEDIGT",          "Erledigt",         "dunkelgruen", "Preset19", "preset19"),
    ("NACHFASSEN",        "Nachfassen",       "hellblau",   "Preset10", "preset10"),
]

_ALL: list[MasterCategoryDef] = [
    MasterCategoryDef(key=k, base_label=b, farbe=f, office_color=oc, graph_color=gc)
    for (k, b, f, oc, gc) in _RAW
]
_BY_KEY: dict[str, MasterCategoryDef] = {d.key: d for d in _ALL}


def master_categories() -> list[MasterCategoryDef]:
    """Alle KI-Master-Kategorien (Kopie -> Aufrufer kann nicht mutieren)."""
    return list(_ALL)


def get_category(key: str) -> MasterCategoryDef:
    """Kategorie per Schluessel (wirft bei unbekanntem Key -> Programmierfehler)."""
    d = _BY_KEY.get(key)
    if d is None:
        raise KeyError(f"Unbekannter Kategorie-Key: {key}")
    return d


# --------------------------------------------------------------------------- #
# Funktion A -- Mapping: /categorize-Ergebnis -> GENAU EINE deutsche Kategorie
# --------------------------------------------------------------------------- #
_MEETING_LABELS = ("termin", "meeting", "besprechung", "einladung", "kalender", "call", "zoom")
_INTERNAL_LABELS = ("intern", "internal", "kollege", "team-intern")
_NOTIFICATION_LABELS = (
    "benachrichtigung", "automatisch", "system", "no-reply", "noreply",
    "statusmeldung", "bestaetigung", "tracking", "versandbestaetigung",
)


def _labels_hit(labels, needles) -> bool:
    norm = [str(l).lower() for l in (labels or [])]
    return any(any(n in l for n in needles) for l in norm)


def map_categorize_to_category(res: dict) -> MasterCategoryDef:
    """Reine Abbildung des Backend-Triage-Ergebnisses (/categorize) auf GENAU EINE
    deutsche KI-Kategorie. Deterministische Praezedenz (erste zutreffende Regel
    gewinnt) -- identisch zu mapCategorizeToCategory() in eventCategorize.ts:

      1. Werbung/Newsletter (kategorie=spam)      -> Marketing
      2. Termin/Einladung (Meeting-Label)         -> Besprechung
      3. Internes (Intern-Label)                  -> Interne Info
      4. Antwort noetig                           -> Zu beantworten
      5. Reine Benachrichtigung (System/No-Reply) -> Benachrichtigung
      6. sonst (nur zur Kenntnis)                 -> Zur Kenntnis
    """
    res = res or {}
    kategorie = str(res.get("kategorie", "")).lower()
    labels = res.get("labels", []) or []

    if kategorie == "spam":
        return _BY_KEY["MARKETING"]
    if _labels_hit(labels, _MEETING_LABELS):
        return _BY_KEY["BESPRECHUNG"]
    if _labels_hit(labels, _INTERNAL_LABELS):
        return _BY_KEY["INTERNE_INFO"]
    if res.get("antwort_noetig") is True:
        return _BY_KEY["ZU_BEANTWORTEN"]
    if _labels_hit(labels, _NOTIFICATION_LABELS):
        return _BY_KEY["BENACHRICHTIGUNG"]
    return _BY_KEY["ZUR_KENNTNIS"]


# --------------------------------------------------------------------------- #
# Funktion B -- Uebergangsregeln nach Bearbeitung (reine Funktionen)
# --------------------------------------------------------------------------- #
def next_category_after_send(current_key, *, erwarte_rueckantwort: bool) -> MasterCategoryDef:
    """Uebergang nach dem Versand einer Antwort (spiegelt nextCategoryAfterSend):
      - Rueckantwort erwartet -> "Warte auf Antwort"
      - sonst                 -> "Erledigt"
    """
    if erwarte_rueckantwort is True:
        return _BY_KEY["WARTE_AUF_ANTWORT"]
    return _BY_KEY["ERLEDIGT"]


def follow_up_transition(current_key) -> MasterCategoryDef | None:
    """Zeitbasierter Folgeuebergang (Runbook/Timer, NICHT ereignisgetrieben):
    eine seit laengerem in "Warte auf Antwort" haengende Mail -> "Nachfassen".
    Spiegelt followUpTransition()."""
    if current_key == "WARTE_AUF_ANTWORT":
        return _BY_KEY["NACHFASSEN"]
    return None


# --------------------------------------------------------------------------- #
# Idempotenz- & Nicht-Ueberschreib-Helfer (reine Set-Logik)
# --------------------------------------------------------------------------- #
def compute_master_categories_to_create(existing_names) -> list[MasterCategoryDef]:
    """Welche Master-Kategorien fehlen im Postfach? (idempotentes Anlegen)
    Spiegelt computeMasterCategoriesToCreate(). ``existing_names`` = vorhandene
    masterCategories-displayName-Werte (case-sensitiv, wie Graph liefert)."""
    have = set(existing_names or [])
    return [d for d in _ALL if d.display_name not in have]


def compute_categories_to_add(existing, desired: MasterCategoryDef) -> list[str]:
    """Funktion A -- welche Kategorie(n) am Item ergaenzen? (nur hinzufuegen)
    Spiegelt computeCategoriesToAdd():
      - ist bereits IRGENDEINE KI-Kategorie gesetzt -> [] (schon triagiert, idempotent),
      - ist die gewuenschte Kategorie schon da       -> [],
      - sonst -> [desired.display_name].
    Manuelle Nutzer-Kategorien bleiben IMMER unangetastet (wir entfernen hier nie)."""
    names = existing or []
    if any(is_ki_category(n) for n in names):
        return []
    if desired.display_name in names:
        return []
    return [desired.display_name]


@dataclass(frozen=True)
class TransitionPlan:
    to_remove: list[str]   # AUSSCHLIESSLICH alte KI-Kategorien (nie manuelle)
    to_add: list[str]      # die neue Ziel-Kategorie, falls noch nicht vorhanden


def compute_transition(existing, nxt: MasterCategoryDef) -> TransitionPlan:
    """Funktion B -- Umsetzen einer KI-Kategorie am Item: alte KI-Kategorie(n)
    entfernen, neue setzen. Spiegelt computeTransition(). Entfernt NUR
    KI-praefixierte Kategorien (und nicht die neue Ziel-Kategorie); manuelle
    Nutzer-Kategorien werden NIE entfernt."""
    names = existing or []
    to_remove = [n for n in names if is_ki_category(n) and n != nxt.display_name]
    to_add = [] if nxt.display_name in names else [nxt.display_name]
    return TransitionPlan(to_remove=to_remove, to_add=to_add)
