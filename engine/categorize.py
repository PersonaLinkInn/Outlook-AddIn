"""categorize_mail: Posteingangs-Triage einer einzelnen Mail.

Vertrag (backend-api-design / POST /categorize):
  Input : sender, subject, body
  Output: {kategorie, dringlichkeit, antwort_noetig, labels[], ki_generiert: true}

Leichtgewichtige Klassifikation (ohne Entwurf). Keine Secrets im Code.
"""
from .llm import TIER_FAST, llm_complete
from ._util import (INJECTION_GUARD, fence_untrusted, parse_json_block,
                    sprach_hinweis)

KATEGORIEN = ("erstanfrage", "bestandskunde", "reklamation", "lieferant",
              "spam", "sonstiges")
DRINGLICHKEITEN = ("hoch", "normal", "niedrig")


def categorize_mail(cfg, sender, subject, body, sprache="de"):
    """Klassifiziert eine Mail nach Kategorie/Dringlichkeit und vergibt Labels."""
    system = (
        "Du bist ein E-Mail-Triage-Assistent eines deutschen Solar-/Photovoltaik-"
        "Fachbetriebs. Klassifiziere die eingegangene E-Mail. Bewerte nur den "
        "vorliegenden Text; erfinde nichts.\n\n"
        "Antworte AUSSCHLIESSLICH mit gueltigem JSON, ohne Markdown, in genau "
        "diesem Format:\n"
        '{"kategorie": "erstanfrage|bestandskunde|reklamation|lieferant|spam|sonstiges",'
        '"dringlichkeit": "hoch|normal|niedrig",'
        '"antwort_noetig": true,'
        '"labels": ["kurzes-label", "kurzes-label"]}\n'
        "'labels': 1-4 knappe, kleingeschriebene Schlagworte zur Sortierung "
        "(z. B. 'angebot', 'photovoltaik', 'rechnung', 'garantie', 'storno'). "
        "'dringlichkeit'=hoch nur bei klaren Signalen (Totalausfall, 'dringend', "
        "kurzfristige Frist). Bei Werbung/Newsletter: kategorie=spam, "
        "antwort_noetig=false. " + sprach_hinweis(sprache) + INJECTION_GUARD
    )
    user_msg = fence_untrusted(body, sender=sender, subject=subject, limit=6000)

    # Vorstufe -> guenstiges Modell (Zwei-Modell-Split, s. engine/llm.py).
    text = llm_complete(cfg, system, user_msg, max_tokens=400, tier=TIER_FAST)
    parsed = parse_json_block(text)

    kategorie = str(parsed.get("kategorie", "sonstiges")).strip().lower()
    if kategorie not in KATEGORIEN:
        kategorie = "sonstiges"
    dringlichkeit = str(parsed.get("dringlichkeit", "normal")).strip().lower()
    if dringlichkeit not in DRINGLICHKEITEN:
        dringlichkeit = "normal"
    labels = [str(x).strip().lower() for x in (parsed.get("labels", []) or []) if str(x).strip()]

    return {
        "ki_generiert": True,
        "kategorie": kategorie,
        "dringlichkeit": dringlichkeit,
        "antwort_noetig": bool(parsed.get("antwort_noetig", True)),
        "labels": labels[:4],
    }
