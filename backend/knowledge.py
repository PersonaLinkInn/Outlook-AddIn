"""Laden der Wissensbasis fuer /draft, /summary, /categorize.

Default-Quelle (funktionaler Nachweis): tests/spike_b/wissensbasis_sample.txt
(Muster, fiktiv). Pfad konfigurierbar via Env KNOWLEDGE_PATH. Wird einmal beim
App-Start gelesen und gecacht -- die Datei enthaelt KEINE Secrets und keine PII.
"""
from __future__ import annotations

import logging
from pathlib import Path

log = logging.getLogger("backend.knowledge")


def load_knowledge(path: str) -> str:
    """Liest die Wissensbasis als Text. Fehlt die Datei, wird leer
    zurueckgegeben (ein Entwurf bricht nie -- die Engine groundet dann ohne KB)."""
    if not path:
        return ""
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8")
        log.info("Wissensbasis geladen (%d Zeichen) aus %s", len(text), p.name)
        return text
    except FileNotFoundError:
        log.warning("Wissensbasis nicht gefunden: %s -- fahre ohne KB fort", p)
        return ""
    except OSError as e:
        log.warning("Wissensbasis nicht lesbar (%s) -- fahre ohne KB fort", e)
        return ""
