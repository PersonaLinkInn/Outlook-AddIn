# engine/ — KI-Kern (Python)

**Revier:** `engine-extractor` · **lädt Skills:** dsgvo-compliance, session-coordination

Wiederverwendbarer KI-Kern, herausgelöst aus dem Alt-Monolithen `EmailAssistent.py`.

## Inhalt (Soll)
- `llm_complete(cfg, system, user_msg, max_tokens, timeout)` — Provider-Abstraktion
  (`cfg["ai_provider"] ∈ {anthropic, azure_openai}`); `call_claude` = Anthropic-Impl.
- `retrieve_knowledge(query, k)` — zuerst lokales BM25/Keyword, Schnittstelle offen für Azure AI Search.
- `analyze_and_draft(...)` — nutzt `retrieve_knowledge` statt Volltext-Prompt-Stuffing.

## DoD
Entwurf für eine Testmail real erzeugt, >= gleich gut wie Alt-Prototyp; Tests grün (`tests/`).
Keine Secrets im Klartext. Freigabe durch `security-compliance-guard`.
