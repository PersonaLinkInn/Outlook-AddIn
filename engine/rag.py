"""Lokales Retrieval (BM25-light) plus Dispatcher.

Statt die GESAMTE Wissensbasis in den Prompt zu legen, werden nur die fuer die
Anfrage relevantesten Abschnitte ausgewaehlt. Reines Python (keine Cloud, keine
neuen Abhaengigkeiten). Greift erst, wenn die Wissensbasis das Zeichen-Budget
uebersteigt; kleine Wissensbasen werden weiter vollstaendig uebergeben.

``retrieve_context`` kennt aktuell nur das Backend ``local``. Die Schnittstelle
bleibt offen fuer ein spaeteres ``azure_search`` (Phase 1+).
"""
import math
import re

RAG_CHAR_BUDGET = 6000    # ab dieser Groesse wird retrievt statt voll uebergeben
RAG_CHUNK_CHARS = 1100    # Zielgroesse eines Chunks (~275 Tokens)
RAG_TOP_K = 6

_RAG_STOPWORDS = set(
    "der die das und oder ein eine einen einem eines dem den des im in an auf für "
    "mit von zu zum zur ist sind war wird werden bei aus als auch nicht wir sie ihr "
    "ihre uns sich wenn dass es am dies diese dieser noch nur über unter vor".split())


def _rag_tokenize(text):
    toks = re.findall(r"[a-zA-ZäöüÄÖÜß0-9]+", (text or "").lower())
    return [t for t in toks if len(t) > 2 and t not in _RAG_STOPWORDS]


def _rag_chunks(knowledge):
    """Zerlegt die Wissensbasis entlang Datei-Trennern ('--- ...') und Absaetzen
    und buendelt sie auf die Chunk-Zielgroesse."""
    blocks = re.split(r"\n(?=--- )|\n\s*\n", knowledge)
    chunks, cur = [], ""
    for b in blocks:
        b = b.strip()
        if not b:
            continue
        if len(cur) + len(b) + 1 <= RAG_CHUNK_CHARS:
            cur = (cur + "\n" + b).strip()
        else:
            if cur:
                chunks.append(cur)
                cur = ""
            while len(b) > RAG_CHUNK_CHARS:          # uebergrossen Block hart schneiden
                chunks.append(b[:RAG_CHUNK_CHARS])
                b = b[RAG_CHUNK_CHARS:]
            cur = b
    if cur:
        chunks.append(cur)
    return chunks


def retrieve_knowledge(knowledge, query, k=RAG_TOP_K, budget=RAG_CHAR_BUDGET):
    """Relevanteste Wissensbasis-Abschnitte zur Anfrage (BM25-artig).
    Kleine Wissensbasen werden unveraendert (vollstaendig) zurueckgegeben."""
    knowledge = (knowledge or "").strip()
    if len(knowledge) <= budget:
        return knowledge
    chunks = _rag_chunks(knowledge)
    if len(chunks) <= 1:
        return knowledge[:budget]
    q_terms = list(dict.fromkeys(_rag_tokenize(query[:4000])))   # eindeutige Begriffe
    if not q_terms:
        return knowledge[:budget]

    chunk_toks = [_rag_tokenize(c) for c in chunks]
    N = len(chunks)
    df = {}
    for toks in chunk_toks:
        for t in set(toks):
            df[t] = df.get(t, 0) + 1

    scored = []
    for i, toks in enumerate(chunk_toks):
        if not toks:
            continue
        tf = {}
        for t in toks:
            tf[t] = tf.get(t, 0) + 1
        score = 0.0
        for qt in q_terms:
            f = tf.get(qt, 0)
            if not f:
                continue
            idf = math.log(1 + (N - df.get(qt, 0) + 0.5) / (df.get(qt, 0) + 0.5))
            score += idf * (f * 2.2) / (f + 1.2)     # BM25-light (ohne Laengennorm)
        if score > 0:
            scored.append((score, i))
    if not scored:
        return knowledge[:budget]

    scored.sort(reverse=True)
    chosen, total = [], 0
    for _score, i in scored[:k]:
        c = chunks[i]
        if chosen and total + len(c) > budget:
            break
        chosen.append(i)
        total += len(c)
    chosen.sort()                                    # Originalreihenfolge beibehalten
    return "\n\n---\n\n".join(chunks[i] for i in chosen)


def retrieve_context(cfg, knowledge, query):
    """Dispatcher: waehlt den Retrieval-Backend nach cfg['rag_backend'].
    Aktuell nur 'local' (BM25-light). 'azure_search' ist Phase 1+ und faellt
    still auf das lokale Retrieval zurueck -- ein Entwurf bricht nie."""
    backend = (cfg.get("rag_backend") or "local").strip().lower()
    if backend == "azure_search":
        # Phase 1+: Azure AI Search noch nicht angebunden -> lokaler Fallback.
        pass
    return retrieve_knowledge(knowledge, query)
