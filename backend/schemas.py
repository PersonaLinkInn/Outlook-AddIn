"""pydantic-Schemas -- spiegeln exakt die WS-1-Engine-Ein-/Ausgaben.

Enum-Werte und Defaults stammen aus engine/_util.py bzw. dem WS-2-Auftrag:
  ton=sachlich, laenge=mittel, sprache=de, varianten=1, mode=reply.
Sprach-/Optionswerte sind verbindlich (Vertrag mit backend-api-design).
"""
from __future__ import annotations

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


# --------------------------------------------------------------------------- #
# Enums (spiegeln engine/_util.py: TON_WERTE, LAENGE_WERTE, MODE_WERTE)
# --------------------------------------------------------------------------- #
class Ton(str, Enum):
    sachlich = "sachlich"
    freundlich = "freundlich"
    knapp = "knapp"
    foermlich = "förmlich"


class Laenge(str, Enum):
    kurz = "kurz"
    mittel = "mittel"
    lang = "lang"


class Mode(str, Enum):
    reply = "reply"
    improve = "improve"


# --------------------------------------------------------------------------- #
# Gemeinsame Eingangs-Bausteine
# --------------------------------------------------------------------------- #
class MailIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    von: str = ""
    betreff: str = ""
    body: str = ""


class ThreadMessage(BaseModel):
    """Eine Nachricht im Thread (engine.summary akzeptiert genau diese Felder)."""
    model_config = ConfigDict(extra="ignore")
    von: str = ""
    betreff: str = ""
    datum: str = ""
    body: str = ""


class DraftOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ton: Ton = Ton.sachlich
    laenge: Laenge = Laenge.mittel
    sprache: str = "de"
    varianten: int = Field(default=1, ge=1, le=3)
    mode: Mode = Mode.reply


# --------------------------------------------------------------------------- #
# Requests
# --------------------------------------------------------------------------- #
class DraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mail: MailIn
    options: DraftOptions = Field(default_factory=DraftOptions)
    nutzer_text: Optional[str] = None       # Pflicht-Quelle fuer mode=improve
    # Schreibstil-Profil des Nutzers (Add-in-Einstellung, anonymisiert gepflegt).
    # Wirkt in der Engine NUR auf die Formulierung (Anrede/Wortwahl/Abschluss),
    # nie als Faktenquelle. Limit muss zu engine.draft.STIL_PROFIL_MAX_CHARS passen.
    stil_profil: Optional[str] = Field(default=None, max_length=6000)
    # True, wenn das Add-in eine echte Nutzer-Signatur ANHAENGT (immer die
    # bestehende Signatur uebernehmen). Dann erzeugt die Engine KEINEN eigenen
    # Abschluss/keine Signatur (verhindert doppelte Grussformel).
    signatur_vorhanden: bool = False


class SummaryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    thread: List[ThreadMessage] = Field(min_length=1)
    sprache: str = "de"


class CategorizeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mail: MailIn
    sprache: str = "de"


class TasksRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mail: MailIn


class StyleProfileRequest(BaseModel):
    """Erzeugt ein Schreibstil-Profil aus GESENDETEN Mails des Nutzers.

    ``samples`` enthaelt AUSSCHLIESSLICH bereits client-seitig ANONYMISIERTE
    Mail-Texte (Klarnamen/Adressen/Telefon entfernt) -- das Backend/die Engine
    sehen nie ein rohes Postfach. Menge/Groesse gekappt (Datenminimierung).
    """
    model_config = ConfigDict(extra="forbid")
    samples: List[str] = Field(min_length=1, max_length=40)
    sprache: str = "de"


class StyleSettingsRequest(BaseModel):
    """Server-seitige Ablage der EIGENEN Schreibstil-Einstellungen des Nutzers
    (L2-Grundlage). Speichert AUSSCHLIESSLICH die App-Settings des angemeldeten
    Nutzers -- anonymisiertes Stilprofil + eigene Signatur, kein Kunden-Mailinhalt.

    Feldnamen sind VERTRAG mit dem Add-in (TS-Interface gleichen Namens).
    Kappung passend zu engine.draft.STIL_PROFIL_MAX_CHARS (stil_profil) bzw. der
    Signatur-Laenge im Add-in (signatur).
    """
    model_config = ConfigDict(extra="forbid")
    stil_profil: str = Field(default="", max_length=6000)
    signatur: str = Field(default="", max_length=1200)


# --------------------------------------------------------------------------- #
# Responses (spiegeln die Rueckgabe-Dicts der Engine-Funktionen)
# --------------------------------------------------------------------------- #
class DraftVariant(BaseModel):
    betreff: str = ""
    antwort: str = ""


class DraftResponse(BaseModel):
    ki_generiert: bool = True
    mode: str
    ton: str
    laenge: str
    sprache: str
    kategorie: str
    dringlichkeit: str
    antwort_noetig: bool
    zusammenfassung: List[str] = []
    varianten: List[DraftVariant] = []
    betreff: str = ""                        # = Variante 1 (rueckwaertskompatibel)
    antwort: str = ""


class SummaryResponse(BaseModel):
    ki_generiert: bool = True
    sprache: str
    zusammenfassung: str = ""
    kernpunkte: List[str] = []
    antwortoptionen: List[str] = []


class CategorizeResponse(BaseModel):
    ki_generiert: bool = True
    kategorie: str
    dringlichkeit: str
    antwort_noetig: bool
    labels: List[str] = []


class TaskItem(BaseModel):
    titel: str
    faelligkeit: Optional[str] = None
    zuweisung_vorschlag: Optional[str] = None
    quelle: str = ""


class TasksResponse(BaseModel):
    ki_generiert: bool = True
    tasks: List[TaskItem] = []
    status: str = "stub"
    hinweis: str = ""


class StyleProfileResponse(BaseModel):
    ki_generiert: bool = True
    stil_profil: str = ""                     # <= 4000 Zeichen (engine.style)
    analysierte: int = 0                      # Anzahl ausgewerteter Mail-Proben


class StyleSettingsResponse(BaseModel):
    """Gespiegelte, server-seitig abgelegte Schreibstil-Einstellungen des
    Nutzers. Feldnamen = VERTRAG mit dem Add-in (TS-Interface gleichen Namens)."""
    stil_profil: str = ""
    signatur: str = ""


class HealthResponse(BaseModel):
    status: str = "ok"
    region: str
    # Ops-Sichtbarkeit (T13): "ok (N Zeichen)" oder "LEER" -- leere Wissensbasis
    # im Deploy soll auffallen, nicht still ohne Faktenquelle laufen.
    wissensbasis: str = ""
