"""summarize_thread: Zusammenfassung eines E-Mail-Threads + Antwortoptionen.

Vertrag (backend-api-design / POST /summary):
  Input : thread = Liste von Nachrichten (dict {von?, betreff?, body} oder str)
  Output: {zusammenfassung, kernpunkte[], antwortoptionen[], ki_generiert: true}

Optional gegroundet auf die Wissensbasis (RAG), damit Antwortoptionen zum
Firmenkontext passen. Keine Secrets im Code.
"""
from .llm import llm_complete
from .rag import retrieve_context
from ._util import parse_json_block, sprach_hinweis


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
        "Antworte AUSSCHLIESSLICH mit gueltigem JSON, ohne Markdown, in genau "
        "diesem Format:\n"
        '{"zusammenfassung": "2-4 Saetze, worum es im Thread geht und was offen ist",'
        '"kernpunkte": ["Stichpunkt", "Stichpunkt"],'
        '"antwortoptionen": ["kurze Handlungs-/Antwortoption", "weitere Option"]}\n'
        "'kernpunkte': 3-5 knappe Stichpunkte (Stichwortstil). "
        "'antwortoptionen': 2-3 konkrete, unterschiedliche moegliche Reaktionen "
        "(je ein knapper Satz), gegroundet auf Thread/Wissensbasis. "
        + sprach_hinweis(sprache)
    )
    user_msg = f"E-Mail-Thread:\n\n{verlauf[:8000]}"

    text = llm_complete(cfg, system, user_msg, max_tokens=900)
    parsed = parse_json_block(text)
    return {
        "ki_generiert": True,
        "sprache": (sprache or "de").strip() or "de",
        "zusammenfassung": str(parsed.get("zusammenfassung", "")).strip(),
        "kernpunkte": list(parsed.get("kernpunkte", []) or []),
        "antwortoptionen": list(parsed.get("antwortoptionen", []) or []),
    }
