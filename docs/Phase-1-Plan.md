# 📦 Phase-1-Plan — Engine & EU-Backend (MailMaestro-orientiert)

**Rolle:** Project-Coordinator · **Stand:** 2026-06-30 · **Status:** geplant, bereit zur Verteilung
**Voraussetzung:** Phase 0 abgeschlossen (Spike A grün, Spike B = Anthropic Interim-Engine).
**Gate (DoD aus Projektplan):** `POST /draft` liefert für Testmail einen ≥ gleich guten, gegroundeten
Entwurf wie der Prototyp; **EU-gehostet**; **Secrets im Key Vault**; funktionaler Nachweis dokumentiert.

---

## 1. Funktions-Benchmark: MailMaestro (MaestroLabs)
Recherchiert 2026-06-30. MailMaestro nutzt ChatGPT/Claude/Gemini, läuft als Outlook-Add-in (Web/Win/Mac),
SOC2/GDPR. Kernfunktionen → unser Phase-1-Backend-Surface:

| MailMaestro-Funktion | Unsere Umsetzung (Phase 1 = Backend) | Differenzierung |
|---|---|---|
| Compose: 3 Entwürfe, Ton/Länge/Sprache (20+) | `POST /draft` mit `varianten`, `ton`, `laenge`, `sprache` | **gegroundet** auf Firmen-Wissensbasis |
| Improve: vorhandenen Text glätten | `POST /draft` `mode:"improve"` | erfindet nichts (Guardrail) |
| Thread-Summary + Antwortoptionen | `POST /summary` | EU-resident |
| Inbox-Labels / Urgent-Flag / Sortierung | `POST /categorize` (kategorie/dringlichkeit/labels) | Engine berechnet das bereits |
| Auto-Draft beim Maileingang | Backend-fähig (Add-in/Trigger in Phase 2) | **4-Augen** vor Versand (Haftungsschild) |

**Bewusst NICHT kopiert:** Auto-Versand. Unser Prinzip bleibt KI-Entwurf → menschliche Freigabe → Versand.

---

## 2. Architektur-Ziel Phase 1
```
engine/   draft.py (reply+improve), summary.py, categorize.py, tasks.py (stub), llm.py, rag.py
backend/  HTTP-Service: /draft /summary /categorize /tasks /health  (FastAPI o. Azure Functions)
          + Entra-Token-Validierung + KI-Kennzeichnung + strukturierte Fehler
infra/    Azure Functions/Container (EU-Region) + Key Vault + Managed Identity + Bicep-IaC
tests/    Unit (llm-Branch/RAG/Endpunkte) + Integration (Testmail → gegroundeter Entwurf)
```

## 3. Skills (Gap-Analyse)
**Vorhanden:** session-coordination, vier-augen-review, officejs-addin, graph-api-reference, dsgvo-compliance.
**Neu angelegt (2026-06-30, dieser Plan):**
- `backend-api-design` — Endpunkt-Verträge, KI-Kennzeichnung, Fehler/Backoff, Token-Validierung.
- `azure-hosting-eu` — EU-Region, Key Vault + Managed Identity, Bicep, Backend-Entra-App, Datenfluss-Doku.

---

## 4. Workstreams & Aufgaben-Verteilung (disjunkte Reviere)

### WS-1 · Engine-Funktionen erweitern — **engine-extractor** (Revier: `engine/`)
- `analyze_and_draft` → Optionen (`ton/laenge/sprache/varianten`) + Modus `reply|improve`.
- Neu: `summarize_thread()`, `categorize_mail()`, `extract_tasks()` (Stub mit echtem Vertrag).
- `ki_generiert: true` in allen Outputs. Gehärtete Guardrails (keine erfundenen Fristen/Preise) erhalten.
- **Skills:** backend-api-design, dsgvo-compliance, session-coordination.
- **DoD:** jede Funktion erzeugt real einen gegroundeten Output (Nachweis), keine hartkodierten Keys.

### WS-2 · HTTP-Service — **engine-extractor** (Revier: `backend/`)
- Endpunkte `/draft /summary /categorize /tasks /health`; pydantic-Schemas; strukturierte Fehler; 429-Backoff.
- Token-Validierungs-Middleware (Audience/Issuer/Signatur) — Vertrag von WS-4.
- **Skills:** backend-api-design. **DoD:** `POST /draft` (Testmail) → Entwurf ≥ Prototyp, lokal lauffähig.
- *Abhängig von WS-1; Audience/Scope aus WS-4.*

### WS-3 · EU-Hosting + Key Vault + IaC — **azure-platform** (Revier: `infra/`)
- Azure Functions/Container in EU-Region; Key Vault + Managed Identity (Anthropic-Key interim, EU-Key später);
  Bicep-IaC; getrennte Umgebungen; Datenfluss-Doku.
- Backend-Entra-App (Audience) registrieren; Multi-Tenant baulich vorbereiten.
- **Skills:** azure-hosting-eu, dsgvo-compliance. **DoD:** Service antwortet aus EU-Region, Secret aus Key Vault.

### WS-4 · Token-/Scope-Vertrag — **graph-integrator** (Revier: `graph/`, beratend)
- Backend-Audience/Scope definieren; wie das Add-in-Token validiert wird; On-Behalf-Of nur falls Graph nötig.
- **Skills:** graph-api-reference, dsgvo-compliance. **DoD:** dokumentierter Token-Vertrag, von WS-2/WS-3 nutzbar.

### WS-5 · Tests & funktionaler Nachweis — **qa-verifier** (Revier: `tests/`)
- Unit: `llm_complete`-Branch (Mock), `retrieve_knowledge`, jeder Endpunkt. Integration: Testmail → gegroundeter
  Entwurf ≥ Prototyp; `/summary`; `/categorize`. Output mitliefern (kein „geschrieben ≠ gelaufen").
- **Skills:** vier-augen-review, session-coordination. **DoD:** Tests laufen real grün, Ausgabe dokumentiert.

### WS-6 · Compliance-Gate — **security-compliance-guard** (read-only)
- Prüfen: kein Klartext-Secret (Key Vault), EU-Residenz dokumentiert, KI-Kennzeichnung vorhanden,
  Token-Validierung korrekt, kein toter/abgekoppelter Code. Funde an den Lead.
- **Skills:** vier-augen-review, dsgvo-compliance, session-coordination. **Gate vor „Phase 1 fertig".**

---

## 5. Reihenfolge & Abhängigkeiten
1. **Start parallel:** WS-1 (Engine), WS-3 (Key Vault/IaC-Gerüst), WS-4 (Token-Vertrag).
2. **Dann:** WS-2 (Backend) — braucht WS-1 + WS-4. Deploy via WS-3.
3. **Begleitend:** WS-5 testet jede Scheibe. **Abschluss:** WS-6 Gate.
4. **Vor Pilot (nicht Phase-1-blockierend, aber gesetzt):** EU-Engine scharf schalten (EU-Residenz-Blocker).

## 6. Risiken (Phase-1-spezifisch)
| Risiko | Gegenmaßnahme |
|---|---|
| EU-Residenz-Blocker bleibt offen | In `azure-hosting-eu` verankert; Provider-Abstraktion lässt Engine tauschen |
| Token-Validierung falsch (Audience-Mismatch) | WS-4 liefert Vertrag VOR WS-2-Implementierung |
| Scope-Creep Richtung MailMaestro-Vollparität | Phase 1 = Backend-Verträge; UI/Auto-Draft erst Phase 2 |
| Klartext-Secret schleicht sich ein | WS-6-Gate + Key-Vault-Pflicht in beiden neuen Skills |
