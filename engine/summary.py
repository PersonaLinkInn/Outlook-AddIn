"""summarize_thread: Zusammenfassung eines E-Mail-Threads + Antwortoptionen.

Vertrag (backend-api-design / POST /summary):
  Input : thread = Liste von Nachrichten (dict {von?, betreff?, body} oder str)
  Output: {zusammenfassung, kernpunkte[], antwortoptionen[], ki_generiert: true}

Optional gegroundet auf die Wissensbasis (RAG), damit Antwortoptionen zum
Firmenkontext passen. Keine Secrets im Code.
"""
from .llm import TIER_FAST, llm_complete
from .rag import retrieve_context
from ._util import (INJECTION_GUARD, fence_untrusted, parse_json_block,
                    sprach_hinweis)


def _flatten_thread(thread):
    """Normalisiert den Thread zu einem nummerierten Klartext-Verlauf."""
    if isinstance(thread, str):
        return thread.strip()
    lines = []
    for i, msg in enumerate(thread or [], start=1):
        if isinstance(msg, str):
            lines.append(f"[Nachricht {i}]\n{msg.strip()}")
            continue
        von = str(msg.get("von", "")).strip()
        betreff = str(msg.get("betreff", "")).strip()
        datum = str(msg.get("datum", "")).strip()
        body = str(msg.get("body", "")).strip()
        kopf = " | ".join(p for p in (f"Von: {von}" if von else "",
                                      f"Betreff: {betreff}" if betreff else "",
                                      f"Datum: {datum}" if datum else "") if p)
        lines.append(f"[Nachricht {i}] {kopf}\n{body}")
    return "\n\n".join(lines)


def summarize_thread(cfg, thread, knowledge="", sprache="de"):
    """Fasst einen Thread zusammen und schlaegt Antwortoptionen vor."""
    verlauf = _flatten_thread(thread)
    kb = retrieve_context(cfg, knowledge or "", verlauf[:4000]) if knowledge else ""

    kb_block = (f"=== WISSENSBASIS (nur fuer passende Antwortoptionen) ===\n{kb}\n"
                "=== ENDE WISSENSBASIS ===\n\n") if kb else ""
    system = (
        "Du bist ein E-Mail-Assistent. Fasse den folgenden E-Mail-Thread fuer einen "
        "vielbeschaeftigten Sachbearbeiter zusammen. Beziehe dich AUSSCHLIESSLICH auf "
        "den tatsaechlichen Thread-Inhalt; erfinde keine Fakten, Preise oder Fristen.\n\n"
        + kb_block +
        "Fasse dich KURZ und STICHPUNKTARTIG. Die Kernpunkte stehen im Vordergrund; "
        "die Zusammenfassung ist nur ein knapper Einstieg.\n"
        "Antworte AUSSCHLIESSLICH mit gueltigem JSON, ohne Markdown, in genau "
        "diesem Format:\n"
        '{"zusammenfassung": "max. 1-2 sehr kurze Saetze, nur der Kern",'
        '"kernpunkte": ["kurzer Stichpunkt", "kurzer Stichpunkt"],'
        '"antwortoptionen": ["kurze Handlungs-/Antwortoption", "weitere Option"]}\n'
        "'kernpunkte': 3-5 sehr knappe Stichpunkte im Stichwortstil "
        "(je max. ~8 Woerter, KEINE ganzen Saetze). "
        "'zusammenfassung': maximal 1-2 sehr kurze Saetze, nur der Kern; "
        "bei trivialem Thread darf sie sehr knapp ausfallen. "
        "'antwortoptionen': 2-3 konkrete, unterschiedliche moegliche Reaktionen "
        "(je ein knapper Satz), gegroundet auf Thread/Wissensbasis. "
        + sprach_hinweis(sprache) + INJECTION_GUARD
    )
    user_msg = fence_untrusted(verlauf, limit=8000, label="E-Mail-Thread")

    # Vorstufe -> guenstiges Modell (Zwei-Modell-Split, s. engine/llm.py).
    text = llm_complete(cfg, system, user_msg, max_tokens=450, tier=TIER_FAST)
    parsed = parse_json_block(text)
    return {
        "ki_generiert": True,
        "sprache": (sprache or "de").strip() or "de",
        "zusammenfassung": str(parsed.get("zusammenfassung", "")).strip(),
        "kernpunkte": list(parsed.get("kernpunkte", []) or []),
        "antwortoptionen": list(parsed.get("antwortoptionen", []) or []),
    }
