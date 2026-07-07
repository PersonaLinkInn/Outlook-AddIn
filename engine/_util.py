"""Geteilte Helfer fuer die Engine-Funktionen.

Reines Python, keine neuen Abhaengigkeiten, keine Secrets.
"""
import json
import re

# Erlaubte Options-Werte (Vertrag mit backend-api-design / WS-2).
TON_WERTE = ("sachlich", "freundlich", "knapp", "förmlich")
LAENGE_WERTE = ("kurz", "mittel", "lang")
MODE_WERTE = ("reply", "improve")

TON_HINWEIS = {
    "sachlich": "Schreibe sachlich und nuechtern, faktenorientiert, ohne Floskeln.",
    "freundlich": "Schreibe freundlich, warm und zugewandt, aber professionell.",
    "knapp": "Schreibe maximal knapp und direkt, nur das Noetigste, keine Ausschmueckung.",
    "förmlich": "Schreibe betont foermlich und formell-hoeflich (klassische "
                "Geschaeftskorrespondenz, durchgehend Sie-Form).",
}
LAENGE_HINWEIS = {
    "kurz": "Halte die Antwort sehr kurz (ca. 2-4 Saetze).",
    "mittel": "Halte die Antwort kompakt (ein kurzer Absatz).",
    "lang": "Die Antwort darf ausfuehrlich sein (mehrere Absaetze), bleibe relevant.",
}


def normalize_option(value, allowed, default):
    """Gibt ``value`` zurueck, wenn es in ``allowed`` liegt, sonst ``default``."""
    v = (value or "").strip().lower() if isinstance(value, str) else value
    return v if v in allowed else default


def clamp_varianten(n):
    """Begrenzt die Variantenzahl auf 1..3 (Vertrag)."""
    try:
        n = int(n)
    except (TypeError, ValueError):
        return 1
    return max(1, min(3, n))


def sprach_hinweis(sprache):
    """Steuert die Antwortsprache (nicht die Sprache der Wissensbasis)."""
    code = (sprache or "de").strip() or "de"
    return (f"Schreibe Betreff und Antworttext in der Sprache mit ISO-639-Code "
            f"'{code}' (Default Deutsch). Die Wissensbasis kann eine andere "
            f"Sprache haben; uebersetze deren Inhalt sinngemaess.")


def parse_json_block(text):
    """Robustes JSON-Parsing der LLM-Antwort.

    Entfernt evtl. Markdown-Codefences und faellt auf den ersten ``{...}``-Block
    zurueck, falls Text drumherum steht. Wirft ``json.JSONDecodeError`` wenn
    kein gueltiges JSON gefunden wird (vom Aufrufer behandelt).
    """
    s = (text or "").strip()
    s = re.sub(r"^```(json)?|```$", "", s, flags=re.MULTILINE).strip()
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", s, re.DOTALL)
        if m:
            return json.loads(m.group(0))
        raise
