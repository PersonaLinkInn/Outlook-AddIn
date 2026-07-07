"""Unit-Tests: lokales Retrieval (engine/rag.py).

Prueft Relevanz (richtiger Abschnitt zur Anfrage), Determinismus (gleiche
Eingabe -> gleiche Ausgabe) und das Budget-Verhalten (kleine Wissensbasis wird
unveraendert durchgereicht). Reine synthetische Daten.
"""
from engine.rag import RAG_CHAR_BUDGET, retrieve_context, retrieve_knowledge

# Eindeutige, seltene Marker je Abschnitt -> erlauben Relevanz-Assertions.
SECTIONS = {
    "zzzwechsel": "Wechselrichter Reklamation Service Fehlercode Modell Pruefung",
    "zzzstorno": "Storno Auftragsruecknahme Anzahlung Rueckerstattung Frist",
    "zzzgarantie": "Garantie Gewaehrleistung Module Seriennummer Kaufbeleg",
    "zzzpreis": "Preis Richtwert Kompaktanlage Standardanlage Batteriespeicher",
    "zzzprozess": "Erstanfrage Vor-Ort-Termin Dachvermessung Verbrauchsanalyse",
    "zzzkontakt": "Geschaeftszeiten Hotline Telefon Adresse Ansprechpartner",
}


def _build_large_kb(section_chars=1050):
    """Baut eine Wissensbasis ueber dem Retrieval-Budget mit klar getrennten
    Abschnitten. Jeder Abschnitt enthaelt genau EINEN eindeutigen Marker und wird
    deterministisch auf ``section_chars`` (< RAG_CHUNK_CHARS) aufgefuellt, damit
    er ein eigener Chunk bleibt. 6 Abschnitte * ~1050 > 6000 (Budget)."""
    blocks = []
    for marker, terms in SECTIONS.items():
        block = f"--- ABSCHNITT {marker} ---\nEindeutiger Marker: {marker}. "
        sentence = (f"{terms}. Dieser Abschnitt behandelt {marker} im "
                    "fachlichen Kontext des Solar-Fachbetriebs. ")
        while len(block) < section_chars:
            block += sentence
        blocks.append(block)
    kb = "\n\n".join(blocks)
    assert len(kb) > RAG_CHAR_BUDGET, f"KB zu klein ({len(kb)}); Test braucht > Budget"
    return kb


def test_small_kb_returned_unchanged():
    """Wissensbasis unter Budget -> vollstaendig (kein Retrieval)."""
    small = "Nur ein kurzer Wissensbasis-Text."
    assert retrieve_knowledge(small, "egal welche anfrage") == small


def test_retrieval_selects_relevant_chunk():
    """Anfrage mit einem Marker liefert den passenden Abschnitt und NICHT die
    anderen (Beleg fuer Relevanz, nicht bloss Voll-Durchreichen)."""
    kb = _build_large_kb()
    out = retrieve_knowledge(kb, "Frage zu zzzstorno und Rueckerstattung")
    assert "zzzstorno" in out
    # Mindestens ein Distraktor-Marker darf NICHT enthalten sein.
    assert "zzzwechsel" not in out
    assert "zzzgarantie" not in out
    # Es wurde tatsaechlich gekuerzt (nicht die ganze KB).
    assert len(out) < len(kb)


def test_retrieval_different_query_different_chunk():
    """Andere Anfrage -> anderer Abschnitt (Selektion ist anfrageabhaengig)."""
    kb = _build_large_kb()
    out_w = retrieve_knowledge(kb, "zzzwechsel Fehlercode am Display")
    out_p = retrieve_knowledge(kb, "zzzpreis fuer eine Anlage")
    assert "zzzwechsel" in out_w and "zzzpreis" not in out_w
    assert "zzzpreis" in out_p and "zzzwechsel" not in out_p


def test_retrieval_is_deterministic():
    """Gleiche Eingabe -> identische Ausgabe (kein Zufall, reproduzierbar)."""
    kb = _build_large_kb()
    q = "zzzgarantie Seriennummer Kaufbeleg"
    a = retrieve_knowledge(kb, q)
    b = retrieve_knowledge(kb, q)
    assert a == b


def test_retrieval_no_matching_terms_graceful():
    """Anfrage ohne Treffer -> gibt Anfang der KB (Budget) zurueck, bricht nie."""
    kb = _build_large_kb()
    out = retrieve_knowledge(kb, "xxxnichtvorhandenerbegriff")
    assert out and len(out) <= RAG_CHAR_BUDGET


def test_retrieve_context_dispatch_local():
    kb = _build_large_kb()
    via_ctx = retrieve_context({"rag_backend": "local"}, kb, "zzzstorno Frist")
    direct = retrieve_knowledge(kb, "zzzstorno Frist")
    assert via_ctx == direct


def test_retrieve_context_azure_search_falls_back_to_local():
    """'azure_search' ist Phase 1+ -> faellt still auf lokales Retrieval zurueck
    (ein Entwurf bricht nie)."""
    kb = _build_large_kb()
    out = retrieve_context({"rag_backend": "azure_search"}, kb, "zzzpreis Anlage")
    assert "zzzpreis" in out
