# tests/ — Tests & funktionaler Nachweis

**Revier:** `qa-verifier` · **lädt Skills:** vier-augen-review, session-coordination

Liefert den **funktionalen Nachweis**, auf dem alle Freigaben beruhen.

## Inhalt (Soll)
- Engine/Backend: Unit-Tests `llm_complete`-Verzweigung (Mock), `retrieve_knowledge`, `/draft`.
- Add-in: Smoke-Test des Task-Pane-Flows inkl. 4-Augen-Freigabeschritt.
- **Antwortqualität A/B:** EU-Engine vs. Baseline an echten, **anonymisierten** Mails.
- CRM: reale Mail → vorgeschlagener → bestätigter Task.

## Regeln
- Ein Test zählt erst, wenn er **real durchläuft** — Output mitliefern.
- Testdaten anonymisieren; keine echten PII ins Repo.
- Rote Tests ehrlich melden, nicht überspringen.
