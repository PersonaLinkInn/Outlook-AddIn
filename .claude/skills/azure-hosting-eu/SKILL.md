---
name: azure-hosting-eu
description: EU-residentes Hosting für die Engine — Azure Functions/Container in EU-Region, Key Vault + Managed Identity, Bicep-IaC, Entra-App für das Backend, Datenfluss-Doku. Laden bei infra/-Arbeit und Deploy.
---

# Azure-Hosting EU — Plattform-Muster

Muster für die DSGVO-konforme Hosting-Basis (`infra/`). Datenresidenz ist Pflicht **und**
Verkaufsargument — nichts verlässt unbeabsichtigt die EU.

## Region & Compute
- **EU-Region zwingend:** Germany West Central (DE-Jurisdiktion) oder Sweden Central. Konsistent
  mit der EU-Engine-DataZone aus `docs/Spike-B-Engine-EU.md`.
- **Compute:** Azure Functions (Python) für die Endpunkte ODER Container App. Start: Functions
  (schnell, günstig, skaliert auf null). Plan-Region = EU.

## Secrets — Key Vault + Managed Identity (Pflicht)
- **Kein Klartext-Secret** in Code/Config/Repo (behebt die Alt-Sicherheitsschuld `config.json`).
- LLM-Keys (Anthropic interim; EU-Engine-Key später) liegen im **Azure Key Vault**.
- Backend zieht sie zur Laufzeit via **System-Managed-Identity** (`DefaultAzureCredential` →
  Key Vault Reference), kein Key im App-Setting-Klartext.
- Key-Rotation vorgesehen; getrennte Vaults/Secrets je Umgebung (dev/pilot).

## Entra-App (Backend)
- Eigene App-Registrierung als **API** (Audience), gegen die das Add-in-Token validiert wird.
- Scope/Consent mit `graph-integrator` abstimmen; Multi-Tenant baulich vorbereiten, zunächst Pilot-Tenant.

## IaC & Deploy
- **Bicep** (oder Terraform): Function/Container, Key Vault, App Insights, Identity, Rollen-Zuweisungen
  reproduzierbar. Getrennte Umgebungen (dev/pilot).
- **Datenfluss dokumentieren:** welche Daten gehen wohin, welche Region, welcher Subverarbeiter (AVV-Kette).
- Observability: App Insights, aber **keine Mail-Inhalte loggen** (Korrelations-ID).

## EU-Residenz-Blocker (offen, aus Phase 0)
Interim-Engine ist Anthropic (US-Pfad) → **vor Pilot mit echten Mails** EU-residente Engine scharf
schalten (Mistral-DataZone reaktivieren ODER Anthropic-EU/Bedrock-EU). Hosting muss das ohne Umbau
zulassen (Provider-Abstraktion in `engine/llm.py` ist vorhanden).

## DoD
Service **real deploybar** und antwortet aus EU-Region; Secret nachweislich aus Key Vault gezogen
(nicht aus App-Setting-Klartext); Datenfluss-Doku liegt vor; Freigabe durch `security-compliance-guard`.
