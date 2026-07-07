# 📋 Projektplan — Pivot zum Outlook-Add-in (KI-gestützter, EU-gehosteter Workflow)

**Rolle:** Project-Coordinator · **Stand:** 2026-06-25 · **Status:** beschlossen (Weichen gestellt)
**Kanonische Kopie** im eigenständigen Projekt `Outlook-Add-In EmailAssistant`.
**Ursprungs-/Referenzdocs** (im Altprojekt `EmailAssistant Schmidt - Kopie/docs/`): `Roadmap-Empfehlungen.md`
(Workstream C wird vom optionalen Track zum **Rückgrat**), `MS-Graph-Plan.md`, `Outlook-Synchronisation.md`.

> Dieses Dokument ist die **strategische Planungs-Grundlage** dieses Projekts.
> Operative Parallel-Koordination regelt das Skill `session-coordination` + die `.claude/agents/`-Rollen.

---

## 1. 🎯 Zielbild (vom Nutzer bestätigt)

Ein **auf Outlook basierender, durch KI erweiterter Client** mit:
- **E-Mail-Bearbeitung:** KI erstellt automatisiert Antwort­entwürfe — Versand **nur nach 4-Augen-Freigabe**.
- **KI-CRM (light):** KI erkennt Aufgaben aus E-Mails, schlägt sie vor und verteilt sie.
- **Individuelles GUI**, das sich **möglichst wie Outlook** anfühlt und **voll synchron** mit dem bestehenden Outlook-Account läuft.

### Getroffene Architektur-Entscheidungen
| Weiche | Entscheidung | Konsequenz |
|---|---|---|
| **Architektur** | **Nur Outlook-Add-in** (Office.js) | „Voll synchron" + „wie Outlook" sind **geschenkt** — die App läuft *in* Outlook |
| **Zielmarkt** | **Erst Pilot, dann Produkt** | Single-Tenant-Pilot als Referenz, danach Multi-Tenant-Produktisierung |
| **KI & Daten** | **EU-gehostet** (Azure OpenAI EU / Claude über EU-Pfad) | DSGVO-Verkaufsargument; AVV mit EU-Region; kein US-Transfer |
| **CRM-Umfang** | **Leicht, in Outlook integriert** | Aufgaben als Microsoft To Do/Planner-Tasks → bleibt automatisch synchron |
| **Übergang** | **(A) Sauberer Schnitt** | Desktop-Client-Arbeit einfrieren, Engine herauslösen, auf Add-in pivotieren |
| **Ziel-Clients** | Web, New Outlook, Classic, **Mac** (Mobile zurückgestellt) | Unified-Manifest; zentrale Bereitstellung nötig — Details: `docs/Add-in-Kompatibilitaet.md` |

---

## 2. 🔭 Einschätzung aus 5 Perspektiven (Kurzfassung)

- **Realist:** Kern machbar. Ihr baut *nicht Outlook nach*, sondern *auf M365 via Graph auf*. Der KI-Teil (euer USP) ist am reifsten; „voller Client + Sync" war der teuerste, am wenigsten differenzierende Teil — durch den Add-in-Pivot entfällt er. Pilot in 2–4 Monaten realistisch, verkaufsfertiges Produkt in 9–15 Monaten.
- **Kritiker:** Direkte Konkurrenz zu **Microsoft Copilot**. Antwort auf „Warum nicht Copilot?": *gegroundet auf Firmen-Wissensbasis, EU-gehostet, 4-Augen-Compliance, günstiger.* Altlast: **Klartext-Secrets in `config.json`** — vor jedem Verkauf zu beheben. Risiko: drei schwere Produkte in einem (Client + CRM + KI) — Keil schärfen.
- **Träumer:** E-Mail wird zur **Eingabeschicht eines KI-Arbeitsorchestrators**. 4-Augen = Brücke in regulierte Branchen (Kanzlei/Steuer/Medizin/Versicherung). Branchen-Wissensbasen = Datengraben, den Microsoft nicht pro Firma baut.
- **Unternehmer (Käufer):** Kauft **gesparte Zeit & „nichts fällt durchs Raster"**. Onboarding in Minuten, Outlook bleibt heil, Daten in der EU (schriftlich), Preis pro Platz, messbarer ROI. 4-Augen ist Verkaufsargument, kein Reibungsverlust.
- **Rechtsberater:** DSGVO-Rechtsgrundlage + Transparenz nötig; **AVV** mit jedem Subverarbeiter (EU-Region); **EU AI Act** → KI-Entwürfe kennzeichnen; **BetrVG §87** bei Aufgabenverteilung; **§203 StGB** bei Berufsgeheimnisträgern. Das **4-Augen-Prinzip ist selbst ein Haftungsschild**.

---

## 3. ♻️ Was bleibt, was entfällt (Add-in-Pivot)

| Aus dem Bestand | Schicksal |
|---|---|
| **KI-Logik** (`analyze_and_draft`, `call_claude`, Prompt-Design, Wissensbasis/RAG) | ✅ **Kronjuwel → wird zur Backend-„Engine"** |
| `mailtransport.py` Graph-Helfer | 🟡 teils wiederverwendbar (serverseitig für CRM/Tasks) |
| OAuth2/Entra-Wissen (`OAuth2-Azure-Anleitung.md`) | ✅ wiederverwendbar für Entra-SSO |
| PySide6-GUI, Ribbon-Nachbau, `ui/`-Modularisierung | 🔴 entfällt (Add-in-Task-Pane ersetzt GUI) |
| **Baustein 2: IMAP/SMTP → Graph-Transport** (in Arbeit, fork) | 🔴 **wird obsolet** — Add-in liest Mail via `Office.context.mailbox.item` |
| PyInstaller-Packaging, Offscreen-Import-Gate | 🔴 entfällt (kein Desktop-Artefakt mehr) |

> **Koordinations-Hinweis:** Der „saubere Schnitt" bedeutet, dass die **exklusive Graph-Transport-Sitzung gestoppt/umgelenkt** werden sollte, bevor weitere Zeit in einen obsolet werdenden Transport-Umbau fließt (betrifft das Altprojekt `EmailAssistant Schmidt - Kopie` / dessen `PROJEKT-KOORDINATION.md`).

---

## 4. 🗺️ Phasenplan

| Phase | Ziel | Dauer | Gate (Definition of Done) |
|---|---|---|---|
| **0 · Pivot & Validierung** | Riskanteste Unbekannte als Spike prüfen, Pilot fixieren | 2–4 Wo | Entra-SSO + EU-Engine als Spike nachgewiesen; Pilotfirma + KPIs stehen; DSFA gestartet |
| **1 · Engine & Backend** | KI-Kern aus Monolith lösen, EU-gehostet als Service | 4–6 Wo | `POST /draft` liefert für Testmail ≥ gleich guten Entwurf wie der Prototyp; EU-gehostet; Secrets im Key Vault |
| **2 · Add-in MVP (4-Augen)** | KI-Antwort in echtem Outlook, menschlich freigegeben | 6–8 Wo | Ein Klick → gegroundeter Entwurf → Mensch gibt frei → gesendet; Pilot nutzt real |
| **3 · KI-CRM light** | Aufgaben aus Mails → To Do/Planner, zugewiesen | 6–8 Wo | Reale Mail → bestätigter, zugewiesener Planner-Task (4-Augen) |
| **4 · Härtung & Auswertung** | Robustheit, Sicherheit, Pilot-KPIs messen | 4–6 Wo | Messbarer Nutzen erreicht + Pen-Test/DSFA-Freigabe → Go/No-Go |
| **5 · Produktisierung & GTM** | Multi-Tenant, Onboarding, Recht, Vermarktung | nach Pilot | Self-Service-Onboarding in Minuten; AVV-Template + TOMs; Positionierung steht |

### Detail je Phase

**Phase 0 — Pivot & Validierung**
- Engine als zu erhaltendes Asset identifizieren/herausschälen (logischer Schnitt, noch ohne Umbau).
- Pilotfirma + 1–2 Key-User festnageln; Erfolgs-KPIs definieren (z. B. Antwortzeit, Stunden/Woche, Quote „nichts vergessen").
- **Ziel-Clients & Deployment klären** (siehe `docs/Add-in-Kompatibilitaet.md`): Web, New Outlook Win, Classic Outlook Win, Mac (Mobile zurückgestellt). **M365-Admin-Zugang** der Pilotfirma für die zentrale Bereitstellung sicherstellen.
- **Risk-first Spikes:** (a) Entra-SSO/NAA **+ MSAL-Dialog-Fallback** in minimalem Office.js-Add-in, **getestet auf Classic + Mac via zentraler Bereitstellung** (nicht nur Web-Sideload); (b) Graph-Zugriff auf To Do/Planner & Kontakte; (c) Antwortqualität Azure OpenAI EU vs. aktueller Claude-Entwurf an echten, anonymisierten Mails.
- Recht: DSFA (DPIA) starten, EU-Hosting + AVV-Kette klären.

**Phase 1 — Engine & Backend** *(= Roadmap A1 + B1 + B2 + C1)*
- `retrieve_knowledge(query, k)` (lokales BM25-RAG, später Azure AI Search) + `llm_complete(cfg, ...)` (Provider-Abstraktion, Azure OpenAI EU) + `analyze_and_draft()` aus dem Monolith lösen.
- Als HTTP-Service exponieren: `POST /draft`, `POST /summary`, `POST /tasks`. Hosting EU (Azure Function/Container). **Secrets in Key Vault** (behebt Klartext-`config.json`).
- Entra-App-Registrierung (Multi-Tenant vorbereiten, zunächst Pilot-Tenant).

**Phase 2 — Add-in MVP (4-Augen)** *(= Roadmap C2)*
- **Unified-Manifest (JSON)** + Task-Pane „KI-Antwort". Liest offene Mail via `Office.context.mailbox.item`, ruft `/draft`, fügt via `displayReplyForm` / `item.body.setAsync` ein. Defensiv gegen Requirement Sets.
- **4-Augen-Workflow:** KI-Entwurf → Reviewer-Freigabe → Versand. Reviewer-Rolle/Routing definieren. **KI-Kennzeichnung** (AI Act).
- Auth: Entra-SSO/NAA **+ MSAL-Dialog-Fallback**; Backend validiert Token. **Verteilung: zentrale Bereitstellung (M365-Admin-Center)** — Pflicht für Classic/Mac (Sideload nur Dev). Ziel-Clients: Web, New Outlook, Classic, Mac.

**Phase 3 — KI-CRM light**
- `POST /tasks`: Aufgaben-Extraktion + Zuordnungsvorschlag.
- Schreiben als **Microsoft To Do / Planner-Tasks via Graph** (kein eigenes Datenmodell → bleibt synchron). Zuweisung an Teammitglieder.
- Task-Pane zeigt Vorschläge, **Bestätigung im 4-Augen-Prinzip**.
- Recht: **BetrVG §87** mit Pilotfirma klären (Leistungsüberwachung).

**Phase 4 — Härtung & Auswertung**
- Edge Cases, Graph-Throttling/Backoff, Observability, Audit-Logging (DSGVO).
- Antwortqualität messen (A/B EU-Engine vs. Baseline); RAG verbessern (Azure AI Search bei wachsender KB).
- Pen-Test/Sicherheitsreview; TOMs dokumentieren; DSFA abschließen. Pilot-KPIs → Go/No-Go.

**Phase 5 — Produktisierung & GTM**
- Multi-Tenancy härten; Self-Service-Onboarding (Tenant verbinden + Admin-Consent in Minuten); Billing pro Platz.
- AVV-Template für Kunden, TOMs-Dokument, ggf. ISO-27001-Pfad, Verified Publisher, optional AppSource.
- Positionierung: „Copilot, aber mit eurer Wissensbasis gegroundet, EU-gehostet, mit 4-Augen-Freigabe — günstiger."

---

## 5. 🧰 Methoden

| Bereich | Methode | Begründung |
|---|---|---|
| Problem/Markt | Lean Startup (Build-Measure-Learn) + „Mom-Test"-Interviews | Pilot-first → echtes Nutzerfeedback statt Vermutungen |
| Lieferung | **Kanban / Scrumban** mit WIP-Limits | Ihr arbeitet faktisch schon in „Scheiben" — formalisieren |
| Technik | **Risk-first / Spike-driven** + dünne vertikale Scheiben | Harte Unbekannte zuerst; jede Scheibe auslieferbar |
| Qualität | **4-Augen-Prinzip in der Entwicklung** + CI-Gate | Dasselbe Prinzip wie im Produkt |
| Datenschutz | **Privacy & Security by Design**, DSFA ab Phase 0 | Pflicht + stärkstes Verkaufsargument |
| Zusammenarbeit | Weg vom OneDrive-Git → **Git-Worktrees/Branches** | Committer-only-Workaround ist fragil; sauber isolieren |

---

## 6. ⚖️ Rechtliche Pflicht-Bausteine (querschnittlich)

1. **DSFA/DPIA** ab Phase 0.
2. **AVV-Kette** (EU-Region für LLM + Hosting; M365-DPA besteht; bei US-Anteil SCC + TIA).
3. **EU AI Act:** KI-Entwürfe als KI-generiert kennzeichnen (Transparenz).
4. **BetrVG §87** in Phase 3 mit Pilotfirma (Aufgabenverteilung = mögliche Leistungsüberwachung).
5. **4-Augen als Haftungsschild** dokumentieren; AGB-Haftungsbegrenzung für KI-Output.
6. **§203 StGB** falls Berufsgeheimnisträger als Zielkunden → EU-only/on-prem + Sondervereinbarungen.

---

## 7. ⚠️ Risikoregister (Top 6)

| Risiko | Wirkung | Gegenmaßnahme |
|---|---|---|
| Konkurrenz durch Copilot | hoch | USP scharf: Grounding + EU + 4-Augen + günstiger |
| Entra-SSO/Add-in-Tücken | mittel | Spike in Phase 0 vor Aufbau |
| EU-LLM-Qualität < Erwartung | mittel | A/B-Test in Phase 0; Provider-Abstraktion lässt wechseln |
| DSGVO/Compliance-Lücken | hoch | DSFA + AVV + Key Vault früh; kein Klartext-Secret |
| Graph-Throttling/Limits | mittel | Backoff, Caching, Delta-Queries; Härtung in Phase 4 |
| Scope-Creep (3 Produkte) | hoch | Pilot-first, Phasen-Gates, WIP-Limits |

---

## 8. ▶️ Nächste 3 Schritte

1. **Pivot operativ vollziehen:** im Altprojekt `EmailAssistant Schmidt - Kopie` die Graph-Transport-Sitzung (Baustein 2) anhalten/umlenken.
2. **Engine herauslösen** (Roadmap **B1 + A1**): `analyze_and_draft` + `call_claude` + Wissensbasis hinter `llm_complete()` / `retrieve()` — kleiner Aufwand, sofortiger Nutzen, keine neue Infrastruktur.
3. **Zwei Spikes** parallel: (a) Entra-SSO in minimalem Office.js-Add-in, (b) Antwortqualität Azure OpenAI EU vs. Claude an echten Mails.
