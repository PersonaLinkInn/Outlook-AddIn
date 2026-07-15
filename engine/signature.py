"""signature.py -- server-seitiger Python-Spiegel der fuer den Entwurf noetigen
Signatur-Logik aus ``addin/src/signature.ts`` (Quelle der Wahrheit).

HINTERGRUND (L2 "Entwurf liegt bereit"): Der (gated) Hintergrund-Worker baut
server-seitig einen Antwort-Entwurf und haengt die im Add-in hinterlegte,
server-seitig gespiegelte Nutzer-Signatur VERBATIM an -- exakt so, wie es der
Client heute im Direkt-Antwortfenster tut (``appendSignature`` in signature.ts).
Damit steht in Client- und Server-Pfad dieselbe Signatur unter dem Entwurf.

BEWUSST NUR die fuer den Server noetigen Funktionen:
  * ``normalize_signature`` -- Whitespace-Normalisierung + Kappung.
  * ``append_signature``    -- verbatim anhaengen, idempotent.
Extraktion/Anonymisierung (``extractSignatureFromSent``/``stripSignature``)
laufen AUSSCHLIESSLICH client-seitig (vor jeder Anonymisierung, nie versendet)
und gehoeren NICHT auf den Server -- deshalb hier nicht gespiegelt.

KEINE Secrets, KEINE Netzcalls, KEIN Mail-Inhalt-Speicher. Rein + offline-testbar.
"""
from __future__ import annotations

import re

# Muss zu MAX_SIGNATURE_CHARS in signature.ts UND SIGNATUR_MAX_CHARS in
# backend/settings_store.py passen (dieselbe Kappung ueberall).
MAX_SIGNATURE_CHARS = 1200

# Spiegelt normalizeSignature(): \r\n -> \n, trailing Space/Tab vor \n weg.
_TRAILING_WS_RE = re.compile(r"[ \t]+\n")
_TRAILING_WS_END_RE = re.compile(r"\s+$")


def normalize_signature(raw) -> str:
    """Spiegel von ``normalizeSignature`` (signature.ts): CRLF->LF, entfernt
    Space/Tab am Zeilenende, trimmt aussen und kappt auf ``MAX_SIGNATURE_CHARS``.
    """
    s = str(raw if raw is not None else "")
    s = s.replace("\r\n", "\n")
    s = _TRAILING_WS_RE.sub("\n", s)
    s = s.strip()
    return s[:MAX_SIGNATURE_CHARS]


def append_signature(text, signature) -> str:
    """Spiegel von ``appendSignature`` (signature.ts): haengt die Signatur
    VERBATIM mit einer Leerzeile davor an den Entwurfstext an.

    Idempotent: endet der Text bereits mit der Signatur, bleibt er unveraendert
    (kein Doppel-Anhaengen bei erneutem Lauf). Leere Signatur -> Text unveraendert;
    leerer Text -> nur die Signatur.
    """
    sig = normalize_signature(signature)
    if not sig:
        return text
    body = _TRAILING_WS_END_RE.sub("", text or "")
    if not body:
        return sig
    if body.endswith(sig):
        return body
    return f"{body}\n\n{sig}"
