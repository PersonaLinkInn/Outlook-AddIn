# PersonaLink — Outlook Add-In „E-Mail-Assistent"

KI-gestützter Outlook-Client als **Office.js-Add-in**: liest eingehende E-Mails und
erzeugt auf Basis einer konfigurierbaren **Wissensbasis** Antwortentwürfe — Versand
**nur nach 4-Augen-Freigabe**. Anbieter: **Schneider & Härting GbR (PersonaLink
Innovations)**. Zielkunden: Mittelstand DE; ein Kunde mit strengen
Datenschutzanforderungen steht kurz bevor. Entstanden aus `EmailAssistant Schmidt`.

## Die zentrale Randbedingung (vertragliche Zusage)

Gegenüber Kunden zugesichert: **Die E-Mail-Daten verlassen die EU nicht, werden
nicht dauerhaft gespeichert, nicht an Dritte weitergegeben und nicht zum Training
von KI-Modellen verwendet.** Das ist eine vertragliche Zusage, keine
Absichtserklärung — **jede Codeänderung wird daran gemessen.**

Ausführliches Konzept (Architektur, Rechtspaket, Fahrplan):
https://claude.ai/code/artifact/c977fcaa-4135-4099-a1dc-cb81c05305f6

## Ziel-Architektur (maßgeblich)

*Bestätigt 2026-09-05. **Ist = Ziel** — es läuft kein Umbau.*

Datenweg im Kundenbetrieb:

    Outlook (Add-In, EU-gehostet)
      -> Backend: Azure Function (Germany West Central)
      -> Azure AI Foundry: Mistral-Large-3 (DataZone Germany West Central)
      -> zurück als Antwortentwurf

Feste Entscheidungen:
- **Durchgängige EU-Datenresidenz:** Add-In-Hosting, Backend und Modell liegen in
  der EU (GWC). Auch das **HTTPS-Hosting** der Add-In-Dateien gehört in die EU.
- **Der KI-Pfad ist schlüssellos**, soweit die Plattform es hergibt: Das Backend
  authentifiziert sich per **Managed Identity / Entra-Token**
  (`get_bearer_token_provider`); der Key aus dem Key Vault ist nur dokumentierter
  Fallback (fehlende Credential oder 401/403).
- **Das Add-In ruft das Modell niemals direkt** (Office.js ist im Browserkontext
  lesbar) — immer über das Backend.
- **Add-In ↔ Backend:** Office SSO / Entra ID (Token B,
  `api://<BACKEND_APP_ID>/access_as_user`), validiert nach
  `graph/Token-Contract.md` Sec. 2.1 (`backend/auth.py::TokenValidator`).
- **PersonaLink ist Auftragsverarbeiter** → AVV mit dem Kunden, Azure/Mistral als
  Subverarbeiter (`docs/Datenfluss-AVV.md`).

> **Warum nicht AWS/Bedrock?** Der geplante Pivot auf eine Lambda im AWS-Konto des
> Kunden („Betriebsmodell A") sollte PersonaLink für den KI-Teil aus der
> Auftragsverarbeitung heraushalten. Am **2026-09-05** stellte sich heraus: Der
> Kunde hat **kein eigenes AWS-Konto** — damit war die einzige tragende Begründung
> entfallen, und übrig blieb ein reiner Modellwechsel, für den es keinen Beleg gab
> (die EU-Engine hat das Qualitäts-Gate mit 59,6/60 bestanden).
> **Entscheidung: Pivot gestoppt.** Der Bedrock-Provider im Code bleibt
> funktionsfähig und getestet, ist aber **nicht aktiv**.
> Akte: `docs/Bedrock-Pivot-Plan.md` (eingemottet).

## KI-Modelle

**Aktiv:** `Mistral-Large-3` über `AI_PROVIDER=azure_ai_inference` (Azure AI
Foundry, DataZone Germany West Central) — für Entwürfe **und** Vorstufen.
Menschliches Qualitäts-Gate bestanden (59,6/60, Hard-Gate 0/10); Ratifizierung
(Guard/DSB) und DSFA stehen davon unabhängig weiterhin aus.

**Verboten:** Anthropic direkt über `api.anthropic.com` — **US-gehostet**, darf nie
Produktion sein (nur historischer Fallback in der Provider-Abstraktion).

**Falls Bedrock je reaktiviert wird** (derzeit eingemottet, s. o.): Dann gilt
weiter die **Regel ohne Ausnahme — nur Inferenzprofile mit `eu.`-Präfix**
(Entwürfe `eu.anthropic.claude-sonnet-5`, Vorstufen
`eu.anthropic.claude-haiku-4-5-20251001-v1:0`). Die `global.`/`us.`-Varianten
routen weltweit und brechen die EU-Zusage, **ohne einen Fehler zu werfen**.
Erzwungen bleibt das durch den Runtime-Guard in `engine/llm.py::call_bedrock`
(fail-closed, kein Opt-in, prüft das je Tier tatsächlich gewählte Modell) und den
Scan-Test `tests/test_eu_model_prefix.py` — **beide laufen weiterhin scharf mit**,
damit eine Reaktivierung nicht versehentlich an der EU-Zusage vorbeigeht.
Ebenfalls vorhanden, aber inaktiv: Zwei-Modell-Split (`BEDROCK_MODEL_ID_FAST`) und
Prompt-Caching (`BEDROCK_PROMPT_CACHE`, default AUS, nie gegen echtes Bedrock
verifiziert).

## Harte Regeln für den Code

1. **Keine Persistenz von Mailinhalten.** Verarbeitung ausschließlich im
   Arbeitsspeicher — keine Dateien, DBs, Caches. Auswertungen zählen Metadaten,
   speichern niemals Inhalte.
2. **Keine Mailinhalte in Logs** (auch Debug-Ausgaben, Stack Traces, Fehlerobjekte).
   Vor jedem Logging prüfen, was das Objekt tatsächlich enthält.
3. **Keine Telemetrie an PersonaLink-Server.** Falls überhaupt, dann abschaltbar und
   im Auslieferungszustand aus.
4. **Zugangsdaten** nur über OAuth / Systemschlüsselspeicher (Backend-Secrets: Key
   Vault), nie im Klartext in Code/Konfig. Der **KI-Pfad ist schlüssellos**:
   Entra-Token via **Managed Identity** (`get_bearer_token_provider`); der
   Key-Vault-Key ist ausschließlich dokumentierter Fallback (fehlende Credential
   oder 401/403), kein Regelweg.
5. **TLS 1.2 oder höher** mit Zertifikatsprüfung für alle Verbindungen.
6. **Wissensbasis ist statisch und lesend** — eingehende Kundenmails fließen niemals
   in sie zurück.
7. **Nur zustandslose, synchrone Inferenz-Aufrufe** — beim aktiven Foundry-Pfad
   wie bei jedem künftigen Provider: Der Aufruf darf keinen serverseitigen Zustand
   halten und weder Prompt noch Antwort als Artefakt ablegen. **Verboten:** Files-
   APIs, Batch-Inferenz (schreibt Ergebnisse in einen Speicher), Code-Ausführung —
   die speichern. *(Für Bedrock hieße das konkret: `Converse` und `InvokeModel`
   sind erlaubt.)*
   **Einzige Ausnahme — Prompt-Caching:** zulässig **ausschließlich für den
   statischen System-/Wissensbasis-Block**. Der Cache-Punkt liegt **vor** dem
   Mail-Inhalt; der Mail-Inhalt steht im User-Turn und wird **nie** gecacht. Damit
   bleibt Regel 1 (keine Persistenz von Mailinhalten) unberührt.
   *Präzisiert 2026-09-05 (Entscheidung User).* Die frühere Fassung „nur die
   Bedrock-**Messages**-Schnittstelle" war als Abgrenzung gegen die **speichernden**
   APIs gemeint, wurde aber als Wahl zwischen Converse und InvokeModel gelesen und
   stand damit im Widerspruch zum Code (`engine/llm.py::call_bedrock` nutzt
   Converse). Begründung: `docs/Bedrock-Pivot-Plan.md`, Entscheidung 1.
8. **Menschliche Freigabe ist Standard.** Entwurf statt automatischem Versand —
   Absicherung gegen fehlerhafte Zusagen und sauber gegenüber Art. 50 EU AI Act
   (gilt seit 2026-08-02).

## Beim Entwickeln

Zum Testen **ausschließlich erfundene Daten** (Beispielmails, Namen wie Mustermann,
Demo-Wissensbasis). Echte Kundenmails, Produktionslogs oder reale Postfachadressen
gehören nicht in den Entwicklungsweg — auch nicht zum Debuggen.

## Repo-Layout

```
engine/  KI-Kern: retrieve() + llm_complete() + analyze_and_draft()  (Python)
backend/ Service: /draft /summary /categorize /tasks; Auth          (aktuell Azure Function)
graph/   Entra-SSO + Microsoft Graph (To Do/Planner, Mail-Kontext)
addin/   Office.js Task-Pane: manifest, 4-Augen-UI                   (TypeScript)
infra/   EU-Hosting, IaC (Bicep), Deploy
tests/   Smoke- & Qualitätstests
docs/    Pläne & Referenzen
```

## Stand (Ist = Ziel, Stand 2026-09-05)

- Das **Backend (Azure Function, GWC)** ruft die Engine; Provider über
  `AI_PROVIDER` schaltbar. Aktiv und deployt: **`azure_ai_inference`**
  (Mistral-Large-3, Azure AI Foundry EU). **Kein Umbau im Gange.**
- Die Provider-Abstraktion behält weitere Zweige — `bedrock` (Converse,
  API-Key-Pfad), `anthropic` (US, nie Produktion), `azure_openai` (Legacy). Sie
  sind **inaktiv, aber getestet**: die Abstraktion war schon zweimal der Grund,
  warum ein Anbieterwechsel billig blieb.
- **Bedrock-Pivot: gestoppt 2026-09-05** (kein AWS-Konto beim Kunden →
  Betriebsmodell A trägt nicht). `docs/Bedrock-Pivot-Plan.md` ist eingemottet und
  trägt die vollständige Akte inkl. aller getroffenen Entscheidungen — als
  Grundlage, falls das Thema je zurückkommt. **Nicht als offener Fahrplan lesen.**
- Damit ebenfalls hinfällig: die am selben Tag getroffene Entscheidung, das
  Azure-Backend aus dem Mailinhalts-Pfad zu nehmen (sie war mit Betriebsmodell A
  begründet). **Das Backend bleibt der Weg für Mailinhalte** — mit AVV, wie bisher.
  Die server-seitige Auto-Kategorisierung (Webhook) bleibt davon unberührt:
  weiterhin **default AUS und DSFA-gegated**, aus den ursprünglichen Gründen.

## Arbeitsregeln (Prozess — verbindlich für alle Sitzungen/Teammates)

1. Skill **session-coordination** laden und einhalten (Reviere, committer-only,
   Hot-File-Lock).
2. „fertig/bereit" verlangt **funktionalen Nachweis**, nicht nur Import/Build.
3. Jede Scheibe klein & abgeschlossen; Projekt bleibt **immer lauffähig**.
4. Nur im eigenen Revier ändern; Fremdbedarf melden, nicht selbst anfassen.
5. KI-generierte Inhalte **als KI gekennzeichnet** (EU AI Act).

## Rollen

Lead = `project-coordinator`. Teammates: `engine-extractor`, `addin-developer`,
`graph-integrator`, `azure-platform`, `security-compliance-guard`, `qa-verifier`
(siehe `.claude/agents/`). Team-Start: `docs/TEAM-PROMPT.md`.

## Referenzen

- **▶ START HIER bei neuer Session:** `docs/SESSION-HANDOFF.md` (aktueller Stand + nächste Schritte).
- **Bedrock / EU-Provider:** `docs/Bedrock-Provider.md` · **Pivot-Plan:** `docs/Bedrock-Pivot-Plan.md`.
- **Sicherheitsreview:** `docs/Security-Review-2026-08-26.md`.
- **Phasenplan & Begründung:** `docs/Projektplan-Addin-Pivot.md` (kanonisch).
- **Team starten:** `docs/TEAM-PROMPT.md` · **Settings-Vorlage:** `docs/settings.example.json`.
- **Add-in-Kompatibilität (verbindlich):** `docs/Add-in-Kompatibilitaet.md`.
- Agent Teams sind in `.claude/settings.json` aktiviert (`CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`).

## Add-in-Kompatibilität (entschieden)

- **Ziel-Clients:** Outlook Web, New Outlook Windows, Classic Outlook Windows,
  Outlook Mac. **Mobile vorerst aus dem Scope** (später neu bewerten).
- **Konto:** Microsoft 365 / Exchange Online (Pflicht; IMAP/Gmail = kein Add-in).
- **Manifest:** Unified JSON (Microsoft 365). Classic/Mac über das beim Deploy
  generierte XML-Fallback → **zentrale Bereitstellung (M365-Admin-Center) früh Pflicht**.
- **Auth:** SSO/NAA + **MSAL-Dialog-Fallback** (Pflicht).
- **Coding:** defensiv gegen Requirement Sets (`isSetSupported`), Floor = schwächster Client (Mac).
- **Toolchain:** Agents/Teams Toolkit (VS Code). `addin/` = Node/TS, `backend/` = Python/EU.
