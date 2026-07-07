---
name: backend-api-design
description: HTTP-Service-Verträge für die EU-Engine — Endpunkt-Schemas (/draft, /summary, /categorize, /tasks), KI-Kennzeichnung im Payload, Fehler-/429-Backoff, Token-Validierung. Laden bei Arbeit an engine/ und backend/.
---

# Backend-API-Design — EU-Engine-Service

Verbindliche Vertrags-Konventionen für den Backend-Service (`backend/`), der die Engine
(`engine/`) über HTTP exponiert. Floor = MailMaestro-Funktionsparität, aber gegroundet,
EU-resident und 4-Augen-konform.

## Endpunkt-Surface (Phase 1)
| Endpunkt | Zweck (MailMaestro-Pendant) | Pflicht-Output |
|---|---|---|
| `POST /draft` | Antwortentwurf / „Improve" (Compose + Improve) | `varianten[]`, je `betreff`+`antwort`, `ki_generiert: true` |
| `POST /summary` | Thread-Zusammenfassung (Summarize) | `zusammenfassung`, `kernpunkte[]`, `antwortoptionen[]` |
| `POST /categorize` | Posteingangs-Triage (Inbox labels) | `kategorie`, `dringlichkeit`, `antwort_noetig`, `labels[]` |
| `POST /tasks` | Aufgaben-Extraktion (Phase 3 voll; hier Vertrag+Stub) | `tasks[]` (`titel`, `faelligkeit?`, `zuweisung_vorschlag?`) |
| `GET /health` | Liveness/Readiness | `status: "ok"`, `region` |

## Request/Response-Regeln
- **Schemas explizit** (pydantic o. ä.). Eingang: `mail{von,betreff,body,thread?}` + `options{ton,laenge,sprache,varianten}`.
- `/draft` kennt **zwei Modi**: `mode: "reply"` (aus Mail + Wissensbasis generieren) und
  `mode: "improve"` (vorhandenen `nutzer_text` glätten — Klarheit/Ton/Struktur, nichts erfinden).
- **Optionen** mit Defaults: `ton ∈ {sachlich,freundlich,knapp,förmlich}`, `laenge ∈ {kurz,mittel,lang}`,
  `sprache` (ISO-Code, Default `de`), `varianten ∈ 1..3`.
- **Mehrsprachigkeit:** `sprache` steuert die Antwortsprache, nicht die Wissensbasis-Sprache.

## Querschnitt (Pflicht)
1. **KI-Kennzeichnung (EU AI Act):** jede generierte Nutzlast trägt `ki_generiert: true` — das Add-in
   MUSS das sichtbar machen. Kein „stiller" KI-Text. Siehe Skill `dsgvo-compliance`.
2. **Grounding:** Antworten gegroundet auf die Wissensbasis (RAG). Keine erfundenen Preise/Fristen/Zusagen
   (gehärtete Regeln in `engine/draft.py`).
3. **Secrets:** LLM-Keys NIE im Code/Request — aus Key Vault/Env (siehe Skill `azure-hosting-eu`).
4. **Auth:** jeder Endpunkt außer `/health` validiert das Entra-Token (Audience/Issuer/Signatur).
   Vertrag mit `graph-integrator` abstimmen.
5. **Fehler:** strukturiert (`{error:{code,message}}`), 429 mit exponentiellem Backoff (Engine hat das),
   Timeouts gesetzt. Niemals Stacktraces/Token in der Antwort.
6. **Datenminimierung:** keine Mail-Inhalte loggen; Korrelations-ID statt Klartext.

## DoD (Phase-1-Gate)
`POST /draft` liefert für eine Testmail einen **≥ gleich guten, gegroundeten** Entwurf wie der
Prototyp; läuft EU-resident; Secret aus Key Vault; funktionaler Nachweis (echte Antwort) dokumentiert.
