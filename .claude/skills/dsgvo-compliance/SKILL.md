---
name: dsgvo-compliance
description: DSGVO-/EU-AI-Act-/Secrets-Checkliste für dieses Projekt — EU-Datenresidenz, AVV-Kette, KI-Kennzeichnung, Key Vault, Datenminimierung. Laden bei Architektur-, Hosting-, KI- und Review-Entscheidungen.
---

# DSGVO & Compliance — Projekt-Checkliste

## Datenresidenz (EU)
- E-Mail-Inhalte (= personenbezogene Daten Dritter) dürfen die **EU nicht unbeabsichtigt verlassen**.
- KI **EU-gehostet** (Azure OpenAI EU / Claude über EU-Pfad). Datenfluss dokumentieren.
- **Azure OpenAI:** Bereitstellungstyp **„DataZone" (EU)** wählen — **NICHT** „Global/Worldwide
  Standard" (kann Daten aus der EU routen). EU-Data-Zone-Regionen u. a. Sweden Central, Germany West Central.

## AVV-Kette (Art. 28)
- Mit **jedem** Subauftragsverarbeiter (LLM-Anbieter, Hoster) ein AVV. EU-Region bevorzugen.
- Bei US-Anteil: SCC + Transfer-Impact-Assessment (TIA). M365-DPA mit Microsoft besteht.
- Als SaaS für Kunden: **AVV-Vorlage** + dokumentierte **TOMs** bereithalten.

## EU AI Act
- KI-generierte Inhalte (Antwortentwürfe, Aufgabenvorschläge) **als KI kennzeichnen** (Transparenz).
- KI-Einstufung dokumentieren (voraussichtlich „begrenztes Risiko").

## Secrets & TOMs
- **Keine** Schlüssel/Tokens im Klartext, in Logs oder im Repo → **Azure Key Vault**.
- Verschlüsselung in Transit & at Rest; Zugriffskontrolle; Audit-Logging.

## Datenminimierung
- Nur die Daten verarbeiten/anfordern, die der jeweilige Schritt braucht.
- Testdaten anonymisieren; keine echten PII ins Repo.

## Mitbestimmung (Firmenkunden)
- CRM-Aufgabenverteilung kann **Leistungsüberwachung** sein (BetrVG §87) → Betriebsrat einbinden.

## Berufsgeheimnisträger
- Anwälte/Ärzte/Steuerberater (§203 StGB) → ggf. EU-only/on-prem-KI + Sondervereinbarungen.

> Im Zweifel offizielle Quelle/Justiziar prüfen statt Annahme. 4-Augen-Freigabe ist Teil des Schutzes.
