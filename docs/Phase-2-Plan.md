# 📨 Phase-2-Plan — Add-in MVP (4-Augen), MailMaestro-orientiert

**Rolle:** Project-Coordinator · **Stand:** 2026-06-30 · **Status:** geplant, Dispatch in Wellen
**Voraussetzung:** Phase 1 abgeschlossen & deploy-fest (Backend `/draft /summary /categorize /tasks /health`,
Token-Contract, EU-IaC). **Gate (DoD, Projektplan Phase 2):** In echtem Outlook: ein Klick → gegroundeter
KI-Entwurf → Mensch prüft/bearbeitet → Freigabe → eingefügt/gesendet. Pilot nutzt real. **Kein Auto-Versand.**

---

## 1. Funktions-Mapping: MailMaestro → 4-Augen-UI
Gleiche Funktionen wie MailMaestro, aber jede mündet in den menschlichen Freigabeschritt (kein Auto-Draft/Auto-Send):

| MailMaestro | Phase-2-UI (Add-in) | Backend |
|---|---|---|
| Compose (3 Entwürfe, Ton/Länge/Sprache) | „KI-Antwort"-Pane: Varianten-Auswahl + Ton/Länge/Sprache-Regler | `POST /draft` (varianten/options) |
| Improve (Text glätten) | „Verbessern" auf vom Nutzer getipptem Entwurf | `POST /draft` `mode:improve` |
| Thread-Summary | Zusammenfassungs-Panel beim Öffnen | `POST /summary` |
| Inbox-Labels / Urgent | Kategorie-/Dringlichkeits-Badge | `POST /categorize` |
| Auto-Draft/Auto-Send | **bewusst NICHT** — Mensch gibt frei | — |

**Invariante (technisch nicht umgehbar):** Kein `displayReplyForm`/`setAsync`/Graph-Schreibcall ohne
vorherigen sichtbaren, bestätigten Freigabeschritt. KI-Entwurf **sichtbar als KI gekennzeichnet** (EU AI Act).

## 2. Architektur-Ziel Phase 2 (nur `addin/` neu; Backend steht)
```
addin/  manifest (Unified JSON, Button „KI-Antwort"), Task-Pane-UI:
        - liest offene Mail via Office.context.mailbox.item (defensiv isSetSupported)
        - holt Backend-Token B (Audience=Backend-App, getrennt vom Graph-Token A)
        - ruft /draft /summary /categorize; zeigt Entwurf/Varianten + KI-Badge
        - 4-Augen: editierbar → Freigabe-Button → einfügen/senden; Freigabe protokolliert
backend/ (Phase 1, unverändert) — nur CORS für Add-in-Origin freigeben
graph/  Token-Contract.md (Phase 1) = verbindliche Auth-Referenz
```

## 3. Skills (Gap-Analyse)
**Vorhanden:** session-coordination, vier-augen-review, officejs-addin, graph-api-reference, dsgvo-compliance,
backend-api-design, azure-hosting-eu.
**Neu angelegt (2026-06-30, dieser Plan):**
- `addin-backend-auth` — NAA/MSAL **Dual-Token** (Graph-Token A vs. Backend-Token B), Dialog-Fallback,
  `BACKEND_SCOPE`-Konfig, isSetSupported-Gating, Token nie loggen.
- `addin-4augen-ui` — Implementierung des 4-Augen-Produktflusses: Varianten-Anzeige, KI-Kennzeichnungs-Badge,
  editierbarer Entwurf, Freigabe→Insert, Freigabe-Protokoll, „No-Auto-Send"-Invariante, MailMaestro-Surfacing.

---

## 4. Workstreams & Aufgaben-Verteilung (datei-disjunkt, auch innerhalb `addin/`)

### WS2-2 · Backend-Token im Add-in — **graph-integrator** (Revier: `addin/src/auth.ts` + neue Auth-Helfer)
- `getBackendToken(): Promise<string>` nach Token-Contract §1: NAA `acquireTokenSilent` → Fallback
  `acquireTokenPopup`(dialog.html), Scope `api://<BACKEND_APP_ID>/access_as_user` aus Konfig.
  Bestehenden Graph-Token-Pfad (`auth.ts`) NICHT brechen — Token A bleibt für Graph.
- `BACKEND_APP_ID`/`BACKEND_SCOPE` als Konfig (Platzhalter bis WS-3-Deploy; Dev: gegen `AUTH_DISABLED`-Backend).
- **Skills:** addin-backend-auth, graph-api-reference, dsgvo-compliance, session-coordination.
- **Grenzen:** NUR `auth.ts` (+ ggf. `authConfig.ts`). KEIN package.json/webpack/UI (gehört WS2-1).
- **DoD:** `getBackendToken()` liefert real ein Token-B (gegen Test/Dev-App nachgewiesen) bzw. dokumentierter
  Nachweis, dass es mit registrierter Backend-App (WS-3) sofort läuft. Token nie geloggt.

### WS2-3 · Backend-CORS für Add-in-Origin — **engine-extractor** (Revier: `backend/`)
- CORS erlaubt Add-in-Origin (Dev `https://localhost:3000`, Prod EU-Host konfigurierbar) für die Endpunkte;
  Preflight ok; `Authorization`-Header zugelassen. Endpunkt-Request-Shape unverändert lassen.
- **Skills:** backend-api-design, dsgvo-compliance. **DoD:** Preflight + echter Cross-Origin-Call grün (Test).
- *Klein; unblockt WS2-1s HTTP-Calls.*

### WS2-1 · Task-Pane + 4-Augen-UI — **addin-developer** (Revier: `addin/` außer `auth.ts`)
- Manifest: Button „KI-Antwort" (Lesen- + Verfassen-Surface), Berechtigungen minimal, defensiv gegen
  Requirement Sets (`isSetSupported('Mailbox','1.x')`, Floor = Mac).
- Pane liest offene Mail (`item.subject`, `item.body.getAsync`, `item.from`), ruft via `getBackendToken()`
  (aus WS2-2) `POST /draft` (+ optional `/summary`, `/categorize`); zeigt Entwurf/Varianten + Ton/Länge/Sprache.
- **4-Augen:** Entwurf editierbar, **KI-Badge sichtbar**, „Verbessern" (improve), explizite Freigabe →
  `displayReplyForm`/`item.body.setAsync`; **kein Sendepfad ohne Freigabe**; Freigabe-Event protokollieren (wer/wann).
- Add-in bleibt nach jeder Scheibe sideload-bar & lauffähig.
- **Skills:** addin-4augen-ui, officejs-addin, vier-augen-review, session-coordination.
- **DoD (funktional, im echten Outlook):** Klick → gegroundeter Entwurf erscheint → editieren → Freigabe →
  eingefügt. KI-Kennzeichnung sichtbar. Nachweis wie Spike A (echter Client), nicht „Build OK".

### WS2-4 · Smoke-/Flow-Tests + Test-Matrix — **qa-verifier** (Revier: `tests/`)
- Automatisierbares: „No-Auto-Send"-Invariante (kein Insert/Send ohne Freigabe-Flag), KI-Badge vorhanden,
  Token nicht in Logs, Request/Response-Form gegen Backend-Schemas. Manuell: Test-Matrix Web/New/Classic/Mac.
- **Skills:** vier-augen-review, session-coordination. **DoD:** Tests real grün + dokumentierte Client-Matrix.

### WS2-5 · Compliance-Gate — **security-compliance-guard** (read-only)
- 4-Augen **als Produkt-Spec** prüfen: Freigabe technisch nicht umgehbar, KI-Kennzeichnung sichtbar,
  Freigabe-Protokoll vorhanden, Token-Handling (richtige Audience, nie geloggt), keine Secrets, kein toter Pfad.
- **Skills:** vier-augen-review, dsgvo-compliance, session-coordination. **Gate vor „Phase 2 fertig".**

---

## 5. Reihenfolge & Abhängigkeiten
1. **Wave 1 (parallel):** WS2-2 (Backend-Token, `auth.ts`) + WS2-3 (Backend-CORS, `backend/`) — beide klein, unblocken die UI.
2. **Wave 2:** WS2-1 (Task-Pane 4-Augen-UI) — konsumiert `getBackendToken()` + Endpunkte. (UI-Skelett kann früh starten; HTTP-Calls brauchen Wave 1.)
3. **Wave 3:** WS2-4 (Tests) nach WS2-1; WS2-5 (Gate) als Abschluss.

## 6. Extern / Pre-Pilot (sichtbar halten, nicht Phase-2-blockierend)
- **EU-residente Engine** (US-Anthropic-Blocker) — weiter geparkt; vor echten Kundenmails scharf schalten.
- **Realer Azure-Deploy → `BACKEND_APP_ID`** — für scharfes Backend-Token; Dev läuft gegen lokales `AUTH_DISABLED`-Backend.
- **Zentrale Bereitstellung (M365-Admin der Pilotfirma)** — Pflicht für Classic/Mac (XML-Fallback); Sideload nur Web/New Outlook.
- **Dialog-Redirect** `https://localhost:3000/dialog.html` in Entra ergänzen (`Entra-App-Setup.md`).

## 7. Risiken (Phase-2-spezifisch)
| Risiko | Gegenmaßnahme |
|---|---|
| Backend-Token-Beschaffung (Consent/Audience/NAA) — wahrscheinlichster Stolperstein | WS2-2 isoliert zuerst, gegen Token-Contract §1; Dialog-Fallback Pflicht |
| 4-Augen technisch umgehbar | WS2-5 prüft Invariante; kein Send-Pfad ohne Freigabe-Flag |
| „Läuft im Web" ≠ Classic/Mac | Test-Matrix (WS2-4) + isSetSupported-Floor = Mac |
| Revier-Kollision in `addin/` | auth.ts = graph-integrator, Rest = addin-developer; package.json/webpack nur addin-developer |
